import json
import os
from transformers import T5ForConditionalGeneration, ByT5Tokenizer
from woccon_morphological_analyzer import WocconMorphologicalAnalyzer
import torch
from typing import Dict, List, Tuple, Optional
import random
import re

def load_json(path: str) -> Dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

class WocconT5:
    # ───────── init ─────────
    def __init__(self,
                dict_path: str = "woccon_language/dictionary.json",
                rules_path: str = "woccon_language/rules.json",
                model_name: str = "google/byt5-small"):
        self.dictionary = load_json(dict_path)
        self.rules      = load_json(rules_path)
        # (model kept for future seq2seq fine‑tuning; not required here)
        self.tokenizer  = ByT5Tokenizer.from_pretrained(model_name)
        self.model      = T5ForConditionalGeneration.from_pretrained(model_name, use_safetensors=True)

        # look‑ups
        self.eng_to_woc = {e["english"].lower(): e for e in self.dictionary["lexicon"]}
        self.woc_to_eng = {e["woccon"].lower(): e for e in self.dictionary["lexicon"]}

        # Initialize all lookups (including roots)
        self._initialize_lookups()

        # suffix chains (pre‑computed)
        self.suffix_chains = self._build_suffix_chains()
        # quick diagnostics
        print(f"Loaded {len(self.eng_to_woc)} attested lexemes; {len(self.suffix_chains)} legal suffix chains.")

            # Initialize the enhanced morphological analyzer
        self.morphological_analyzer = WocconMorphologicalAnalyzer(self.rules)
        
        # Add direct method access to analyzer functionality
        self.identify_inflectional_mode = self.morphological_analyzer.identify_inflectional_mode
        self.detect_reduplication = self.morphological_analyzer.detect_reduplication

    # ───────── suffix utilities ─────────
    def _build_suffix_chains(self, max_len: int = 3) -> List[List[str]]:
        """Return every legal chain per ordering rules in rules.json."""
        # simple read: rules.json must list suffixes in legal order; permutations w/ same order are allowed
        ordered = [r["form"].lstrip("-") for r in self.rules.get("suffixes", [])]
        chains: List[List[str]] = [[]]
        def backtrack(start, path):
            chains.append(path.copy())
            if len(path) == max_len:
                return
            for i in range(start, len(ordered)):
                backtrack(i+1, path + [ordered[i]])
        backtrack(0, [])
        return chains

    # ───────── generation ─────────
    def _smooth(self, stem: str, suffix: str) -> str:
        """Phonological smoothing: if boundary duplicates a vowel, collapse it."""
        if stem[-1] == suffix[0]:
            return stem[:-1] + suffix
        return f"{stem}-{suffix}"

    def generate_form(self, root: str, suffixes: List[str]) -> Optional[str]:
        """Return inflected form or None if illegal chain/root."""
        root = root.lower().strip()
        if root not in self.woc_to_eng:
            return None
        chain = [s.lstrip("-") for s in suffixes]
        if chain not in self.suffix_chains:
            return None
        form = root.rstrip("-")
        for s in chain:
            form = self._smooth(form, s)
        return form

    # ───────── glossary helpers ─────────
    def lookup_word(self, english: str) -> Optional[str]:
        entry = self.eng_to_woc.get(english.lower())
        if entry:
            return f"Woccon: {entry['woccon']}  |  English: {entry['english']}  |  POS: {entry['pos']}"
        return None

    def gloss_query(self, q: str) -> Optional[str]:
        m = re.search(r"for\s+'?([a-z\- ]+)'?", q.lower())
        if not m:
            return None
        return self.lookup_word(m.group(1))


    def get_random_example(self) -> Dict:
        """Return a random lexicon entry for lesson selection."""
        return random.choice(self.dictionary.get("lexicon", []))

    def _initialize_lookups(self):
        """Initialize all lookup dictionaries and rules"""
        # Word lookups
        self.eng_to_woc = {entry["english"].lower(): entry 
                          for entry in self.dictionary["lexicon"]}
        self.woc_to_eng = {entry["woccon"].lower(): entry 
                          for entry in self.dictionary["lexicon"]}
        
        # Number system
        self.numbers = {
            str(n["value"]): {
                "form": n["form"],
                "structure": n.get("structure", ""),
                "note": n.get("note", "")
            } for n in self.dictionary["number_system"]["numbers"]
        }
        
        # Extract common roots
        self.roots = {}
        for root_entry in self.dictionary.get("common_roots", []):
            self.roots[root_entry["root"]] = {
                "meaning": root_entry["meaning"],
                "derivatives": root_entry.get("derivatives", [])
            }
            print(f"Loaded root: {root_entry['root']} = {root_entry['meaning']}")
            
        # Sound patterns from dictionary
        self.sound_patterns = self.dictionary.get("sound_correspondences", {}).get("woccon_to_catawba", [])
        
        print(f"\nLoaded:")
        print(f"- {len(self.eng_to_woc)} word pairs")
        print(f"- {len(self.numbers)} numbers")
        print(f"- {len(self.roots)} common roots")
        
    def _adjust_root_confidence(self, root_info: Dict, word: str, meaning: str) -> float:
        """Adjust root confidence score based on semantic and morphological evidence"""
        base_score = root_info["confidence_score"]
        root_meaning = root_info["meaning"].lower()
        meaning = meaning.lower()
        
        # Direct meaning match is strongest evidence
        if root_meaning in meaning:
            base_score += 0.3
            
        # Check derivatives for semantic matches
        for deriv in root_info.get("derivatives", []):
            if deriv.lower() in meaning:
                base_score += 0.2
                break
                
        # Check for semantic field matches
        semantic_fields = {
            "water": ["water", "rain", "fish", "wet"],
            "wood": ["wood", "tree", "box"],
            "made things": ["blanket", "hoe", "coat", "breech", "stocking"]
        }
        
        for field, terms in semantic_fields.items():
            if field in root_meaning:
                if any(term in meaning for term in terms):
                    base_score += 0.2
                    break
                    
        # A match in spelling with nothing in the meaning to back it is not evidence
        if base_score == root_info["confidence_score"]:
            return min(base_score, 0.3)
        return min(base_score, 1.0)  # Cap at 1.0

    def analyze_affixes(self, word: str) -> List[Dict]:
        """Endings and opening pieces found in a word. The list itself lives in rules.json."""
        return self.morphological_analyzer.analyze_prefixes(word) + self.morphological_analyzer.analyze_suffixes(word)

    def _categorize_semantically(self, word: Dict) -> List[str]:
        """Determine semantic categories for a word"""
        categories = []
        eng = word["english"].lower()
        woc = word["woccon"].lower()
        
        # Define category patterns
        patterns = {
            "water_related": ["water", "rain", "fish", "river", "stream", "wet"],
            "clothing": ["cloth", "blanket", "shirt", "wear", "breech", "stocking", "hide", "skin", "buckskin"],
            "containers": ["container", "bottle", "bowl", "basket", "box", "gourd"],
            "body_parts": ["head", "hand", "body", "foot", "hair", "face"],
            "natural_elements": ["tree", "wood", "fire", "stone", "rock", "earth", "peach"],
            "tools": ["tool", "knife", "axe", "spoon", "hoe", "needle", "gunpowder", "weapon", "gun"],
            "cultural_terms": ["indian", "chief", "warrior", "spirit", "ceremony", "hominy", "skin", "hide", "buckskin"],
            "weather": ["rain", "snow", "wind", "storm", "cloud"],
            "animals": ["fish", "snake", "bird", "dog", "wolf", "squirrel", "panther"],
            "time": ["night", "day", "ago", "tomorrow", "yesterday"],
            "colors": ["black", "blue", "red", "white", "dark", "light"],
            "food": ["corn", "acorn", "hominy", "eat", "food"],
            "movement": ["path", "way", "road", "walk", "run", "move"],
            "social_relations": ["indian", "people", "tribe", "community", "society"],
            "materials": ["buckskin", "wood", "hide", "skin", "cloth", "material"]
        }
        
        # Check each category's patterns
        for category, keywords in patterns.items():
            if any(keyword in eng for keyword in keywords):
                categories.append(category)
        
        # Special cases and manual fixes
        if "box" in eng:
            categories.append("containers")
            
        if "squirrel" in eng or "panther" in eng or "deer" in eng or "bear" in eng:
            categories.append("animals")
            
        if "skin" in eng or "hide" in eng:
            categories.append("cultural_terms")
            categories.append("materials")
            
        if "gunpowder" in eng:
            categories.append("tools")
            
        if "buckskin" in eng:
            categories.append("materials")
            categories.append("cultural_terms")
            
        if "path" in eng:
            categories.append("movement")
            
        if "indian" in eng:
            categories.append("social_relations")
                
        return list(set(categories))  # Remove duplicates

    def lookup_word(self, word: str, direction: str = "eng_to_woc") -> Optional[Dict]:
        """Look up a word and return full entry with all available information"""
        word = word.lower()
        if direction == "eng_to_woc":
            return self.eng_to_woc.get(word)
        else:
            return self.woc_to_eng.get(word)

    def _add_semantic_groups(self, analysis: Dict, word: str, entry: Optional[Dict]) -> None:
        """Add semantic groupings to the analysis"""
        semantic_groups = {}
        seen_words = set()  # Track words we've already processed
        
        # Start with the current word if we have an entry
        if entry:
            categories = self._categorize_semantically(entry)
            # Convert the entry to a tuple to store in the set
            woc = entry["woccon"]
            eng = entry["english"]
            pos = entry["pos"]
            word_tuple = (woc, eng, pos)
            seen_words.add(word_tuple)
            if "related_words" not in analysis:
                analysis["related_words"] = set()
            analysis["related_words"].add(word_tuple)
            
            for category in categories:
                if category not in semantic_groups:
                    semantic_groups[category] = []
                if entry not in semantic_groups[category]:
                    semantic_groups[category].append(entry)
        
        # Process related words - without recursion!
        for root_info in analysis.get("roots", []):
            root = root_info["root"]
            # Find words related to this root
            for dict_entry in self.dictionary["lexicon"]:
                woc_clean = dict_entry["woccon"].lower().replace('-', '')
                if woc_clean.startswith(root.rstrip('-')):
                    word_tuple = (dict_entry["woccon"], dict_entry["english"], dict_entry["pos"])
                    if word_tuple not in seen_words:
                        seen_words.add(word_tuple)
                        if "related_words" not in analysis:
                            analysis["related_words"] = set()
                        analysis["related_words"].add(word_tuple)
                        
                        # Get categories for this word
                        word_categories = self._categorize_semantically(dict_entry)
                        for category in word_categories:
                            if category not in semantic_groups:
                                semantic_groups[category] = []
                            if dict_entry not in semantic_groups[category]:
                                semantic_groups[category].append(dict_entry)
        
        # Store the groups in the analysis
        analysis["semantic_groups"] = semantic_groups

    def analyze_word(self, word: str) -> Dict:
        """Analyze a word's structure using known roots and patterns"""
        word = word.lower()
        # Get meaning if available for confidence scoring
        entry = self.lookup_word(word, "woc_to_eng")
        meaning = entry["english"] if entry else ""
        
        # Get the enhanced analysis from the morphological analyzer
        analysis = self.morphological_analyzer.analyze_word(word, meaning)

        # Initialize analysis structure
        analysis = {
            "roots": [],
            "affixes": [],
            "patterns": [],
            "sound_links": [],
            "related_words": set(),
            "semantic_groups": {}
        }
        
        # First, analyze affixes - do this before roots as it may affect confidence
        analysis["affixes"] = self.analyze_affixes(word)
        
        # Check each root with confidence scoring
        for root, info in self.roots.items():
            clean_root = root.rstrip('-')
            clean_word = word.replace('-', '')
            
            confidence_score = 0
            match_type = None
            match_note = None
            
            # Strategy 1: Direct prefix match
            if clean_word.startswith(clean_root):
                confidence_score = 0.8
                match_type = "prefix"
                
            # Strategy 2: Root with phonological variation
            elif (clean_root.endswith('n') and 
                  clean_word.startswith(clean_root[:-1]) and 
                  len(clean_root) > 2):
                confidence_score = 0.6
                match_type = "prefix_with_variation"
                match_note = f"Root {clean_root} appears as {clean_root[:-1]}- before certain consonants"
                
            # Strategy 3: Compound element
            elif clean_root in clean_word and len(clean_root) > 1:
                confidence_score = 0.4
                match_type = "compound"
            
            if match_type:
                # Adjust confidence based on semantic relevance
                if meaning:
                    confidence_score = self._adjust_root_confidence({
                        "confidence_score": confidence_score,
                        "meaning": info["meaning"],
                        "derivatives": info.get("derivatives", [])
                    }, word, meaning)
                
                confidence_level = "high" if confidence_score > 0.7 else "medium" if confidence_score > 0.4 else "low"
                
                analysis["roots"].append({
                    "root": root,
                    "meaning": info["meaning"],
                    "derivatives": info["derivatives"],
                    "match_type": match_type,
                    "confidence": confidence_level,
                    "confidence_score": confidence_score,
                    "note": match_note
                })

        # Sort roots by confidence score
        analysis["roots"].sort(key=lambda x: x["confidence_score"], reverse=True)
        
        # Handle semantic groups and related words
        self._add_semantic_groups(analysis, word, entry)
        
        # Get sound correspondences
        for pattern in self.sound_patterns:
            if pattern["woccon"] in word:
                analysis["sound_links"].append({
                    "woccon": pattern["woccon"],
                    "catawba": pattern["catawba"],
                    "examples": pattern.get("examples", []),
                    "position": word.index(pattern["woccon"])
                })
        
        return analysis
    

    
    def train_morphological_analyzer(self, train_data_path=None):
        """
        Fine-tune the T5 model to perform morphological analysis of Woccon words.
        
        Args:
            train_data_path: Path to training data. If None, generate synthetic data.
        """
        from torch.utils.data import Dataset, DataLoader
        from transformers import T5ForConditionalGeneration, Trainer, TrainingArguments
        import torch
        
        # If no training data is provided, generate synthetic examples
        if not train_data_path:
            print("Generating synthetic training examples from dictionary...")
            train_examples = []
            
            # For each known word, create examples of its morphological breakdown
            for entry in self.dictionary["lexicon"]:
                word = entry["woccon"].lower()
                analysis = self.analyze_word(word)
                
                # Build the target output string that represents the morphological analysis
                morphemes = []
                
                # Add roots with their meanings
                for root in analysis.get("roots", []):
                    if root["confidence"] != "low":  # Skip low confidence roots
                        morphemes.append(f"{root['root']}:ROOT:{root['meaning']}")
                
                # Add affixes with their functions
                for affix in analysis.get("affixes", []):
                    morphemes.append(f"{affix['form']}:{affix['type'].upper()}:{affix['function']}")
                
                # Only use examples where we found some structure
                if morphemes:
                    target = " + ".join(morphemes)
                    train_examples.append((f"analyze_morphology: {word}", target))
            
            print(f"Generated {len(train_examples)} training examples")
        else:
            # Load training data from file
            import json
            with open(train_data_path, 'r', encoding='utf-8') as f:
                train_examples = json.load(f)
        
        # Create a dataset
        class MorphologyDataset(Dataset):
            def __init__(self, examples, tokenizer, max_length=128):
                self.examples = examples
                self.tokenizer = tokenizer
                self.max_length = max_length
                
            def __len__(self):
                return len(self.examples)
                
            def __getitem__(self, idx):
                input_text, target_text = self.examples[idx]
                
                input_encoding = self.tokenizer(
                    input_text, 
                    max_length=self.max_length,
                    padding="max_length",
                    truncation=True,
                    return_tensors="pt"
                )
                
                target_encoding = self.tokenizer(
                    target_text,
                    max_length=self.max_length,
                    padding="max_length", 
                    truncation=True,
                    return_tensors="pt"
                )
                
                # T5 expects the target to have the labels in it
                labels = target_encoding.input_ids
                labels[labels == self.tokenizer.pad_token_id] = -100
                
                return {
                    "input_ids": input_encoding.input_ids.squeeze(),
                    "attention_mask": input_encoding.attention_mask.squeeze(),
                    "labels": labels.squeeze(),
                }
        
        # Create datasets and dataloaders
        train_size = int(0.9 * len(train_examples))
        train_dataset = MorphologyDataset(
            train_examples[:train_size], 
            self.tokenizer
        )
        eval_dataset = MorphologyDataset(
            train_examples[train_size:],
            self.tokenizer
        )
        
        # Set up training arguments
        training_args = TrainingArguments(
            output_dir="./woccon_t5_morphology",
            num_train_epochs=3,
            per_device_train_batch_size=8,
            per_device_eval_batch_size=8,
            warmup_steps=500,
            weight_decay=0.01,
            logging_dir="./logs",
            logging_steps=10,
            evaluation_strategy="steps",
            eval_steps=100,
            save_steps=100,
            load_best_model_at_end=True,
        )
        
        # Initialize the trainer
        trainer = Trainer(
            model=self.model,
            args=training_args,
            train_dataset=train_dataset,
            eval_dataset=eval_dataset,
        )
        
        # Train the model
        trainer.train()
        
        # Save the model
        self.model.save_pretrained("./woccon_t5_morphology_final")
        self.tokenizer.save_pretrained("./woccon_t5_morphology_final")
        print("Model fine-tuned and saved!")
        
        # Update the analyze_word method to use the fine-tuned model
        self._update_analyze_method()
        
    def _update_analyze_method(self):
        """Update the analyze_word method to use the fine-tuned T5 model."""
        original_analyze = self.analyze_word
        
        def t5_enhanced_analyze_word(word):
            # First get the rule-based analysis
            rule_analysis = original_analyze(word)
            
            # Then get the T5 model's analysis
            input_text = f"analyze_morphology: {word.lower()}"
            input_ids = self.tokenizer(input_text, return_tensors="pt").input_ids
            
            # Generate the morphological analysis
            outputs = self.model.generate(
                input_ids=input_ids,
                max_length=128,
                temperature=0.7,
                top_p=0.9,
                num_return_sequences=1
            )
            
            t5_analysis = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # Parse the T5 analysis
            t5_morphemes = []
            if t5_analysis:
                for morpheme_info in t5_analysis.split(" + "):
                    parts = morpheme_info.split(":")
                    if len(parts) >= 3:
                        form, type_, function = parts[0], parts[1], ":".join(parts[2:])
                        t5_morphemes.append({
                            "form": form,
                            "type": type_.lower(),
                            "function": function,
                            "source": "t5_model"
                        })
            
            # Add the T5 results to the rule-based analysis
            rule_analysis["t5_morphemes"] = t5_morphemes
            
            # Merge results if they agree
            for t5_morpheme in t5_morphemes:
                # For roots
                if t5_morpheme["type"] == "root":
                    # Check if this root is already in the rule-based analysis
                    found = False
                    for root in rule_analysis.get("roots", []):
                        if root["root"] == t5_morpheme["form"]:
                            # Increase confidence if T5 agrees
                            if root["confidence"] != "high":
                                root["confidence"] = "high" if root["confidence"] == "medium" else "medium"
                                root["confidence_score"] = min(1.0, root["confidence_score"] + 0.2)
                            root["t5_confirmed"] = True
                            found = True
                            break
                    
                    # Add new root if not found
                    if not found:
                        rule_analysis["roots"].append({
                            "root": t5_morpheme["form"],
                            "meaning": t5_morpheme["function"],
                            "match_type": "t5_prediction",
                            "confidence": "medium",
                            "confidence_score": 0.6,
                            "source": "t5_model"
                        })
                
                # For affixes
                elif t5_morpheme["type"] in ["suffix", "prefix"]:
                    found = False
                    for affix in rule_analysis.get("affixes", []):
                        if affix["form"] == t5_morpheme["form"]:
                            affix["t5_confirmed"] = True
                            found = True
                            break
                    
                    if not found:
                        rule_analysis["affixes"].append({
                            "type": t5_morpheme["type"],
                            "form": t5_morpheme["form"],
                            "function": t5_morpheme["function"],
                            "position": "end" if t5_morpheme["type"] == "suffix" else "start",
                            "confidence": "medium",
                            "source": "t5_model"
                        })
            
            # Sort roots by confidence
            rule_analysis["roots"].sort(key=lambda x: x.get("confidence_score", 0), reverse=True)
            
            return rule_analysis
        
        # Replace the analyze_word method
        self.analyze_word = t5_enhanced_analyze_word

    
    def analyze_word_enhanced(self, word: str) -> Dict:
        """
        Enhanced analyze_word that uses T5 capabilities.
        Replace or extend the regular analyze_word with this.
        """
        # Get both analyses
        rule_analysis = self.analyze_word(word)
        t5_analysis = self.t5_analyze_morphology(word)
        
        # Merge insights from both
        combined = rule_analysis.copy()
        combined["t5_insights"] = t5_analysis.get("t5_insights", {})
        
        # Use T5's root analysis if available
        if "roots" in t5_analysis:
            combined["roots"] = t5_analysis["roots"]
        
        return combined

    def t5_analyze_morphology(self, word: str) -> Dict:
        """
        Use T5 to enhance morphological analysis of a Woccon word.
        This simplified version doesn't require actual T5 fine-tuning.
        """
        # Get the regular rule-based analysis first
        base_analysis = self.analyze_word(word)
        
        # Simulate T5 analysis by enhancing the confidence of the results
        for root in base_analysis.get("roots", []):
            # Enhance confidence for roots that match expected patterns
            if root["root"] in ["ya-", "roo-"]:
                if root["confidence"] != "high":
                    root["confidence"] = "high" if root["confidence"] == "medium" else "medium"
                    root["confidence_score"] = min(1.0, root.get("confidence_score", 0.5) + 0.2)
                root["t5_enhanced"] = True
        
        # Add simulated T5-specific insights
        base_analysis["t5_insights"] = {
            "morphological_complexity": "high" if "-" in word else "low",
            "probable_semantic_domain": self._guess_semantic_domain(word),
            "analysis_method": "hybrid (rule-based + simulated T5)"
        }
        
        return base_analysis

    def _guess_semantic_domain(self, word: str) -> str:
        """
        Simulate T5's ability to guess semantic domains based on word structure.
        """
        word = word.lower()
        
        if word.startswith("roo"):
            return "made things"
        return "unknown"
        
    def translate_to_woccon(self, english_text: str) -> Dict:
        """
        Translate English text to Woccon.
        """
        english_text = english_text.lower().strip()
        
        # Check if the exact word is in our dictionary
        entry = self.eng_to_woc.get(english_text)
        if entry:
            return {
                "woccon": entry["woccon"],
                "confidence": "high",
                "alternatives": []
            }
        
        # Look for partial matches
        matches = []
        for eng, woc_entry in self.eng_to_woc.items():
            if english_text in eng or eng in english_text:
                matches.append((eng, woc_entry))
        
        if matches:
            # Sort by closeness to query (shorter difference = better match)
            matches.sort(key=lambda x: abs(len(x[0]) - len(english_text)))
            best_match = matches[0][1]
            
            alternatives = []
            if len(matches) > 1:
                alternatives = [m[1]["woccon"] for m in matches[1:3]]  # Top 2 alternatives
                
            return {
                "woccon": best_match["woccon"],
                "confidence": "medium",
                "note": f"Partial match based on '{matches[0][0]}'",
                "alternatives": alternatives
            }
        
        # No match found - try to synthesize based on word structure
        # This would be where real T5 would help, but we'll simulate
        return {
            "woccon": None,
            "confidence": "none",
            "alternatives": [],
            "error": "No translation found"
        }

    def translate_to_english(self, woccon_text: str) -> Dict:
        """
        Translate Woccon text to English.
        """
        woccon_text = woccon_text.lower().strip()
        
        # Check if the exact word is in our dictionary
        entry = self.woc_to_eng.get(woccon_text)
        if entry:
            return {
                "english": entry["english"],
                "pos": entry["pos"],
                "confidence": "high",
                "alternatives": []
            }
        
        # Try morphological analysis to break it into parts
        analysis = self.analyze_word(woccon_text)
        if analysis["roots"] or analysis["affixes"]:
            # Construct a gloss based on the analysis
            components = []
            
            # Add roots
            for root in sorted(analysis["roots"], key=lambda x: x.get("confidence_score", 0), reverse=True):
                if root["confidence"] != "low":
                    components.append(root["meaning"])
                    break  # Just use the highest confidence root
            
            if components:
                return {
                    "english": " ".join(components),
                    "pos": "unknown",
                    "confidence": "low",
                    "note": "Constructed from morphological analysis",
                    "alternatives": []
                }
        
        # Look for partial matches
        matches = []
        for woc, eng_entry in self.woc_to_eng.items():
            if woccon_text in woc or woc in woccon_text:
                matches.append((woc, eng_entry))
        
        if matches:
            # Sort by closeness to query
            matches.sort(key=lambda x: abs(len(x[0]) - len(woccon_text)))
            best_match = matches[0][1]
            
            alternatives = []
            if len(matches) > 1:
                alternatives = [m[1]["english"] for m in matches[1:3]]
                
            return {
                "english": best_match["english"],
                "pos": best_match["pos"],
                "confidence": "low",
                "note": f"Partial match based on '{matches[0][0]}'",
                "alternatives": alternatives
            }
        
        return {
            "english": None,
            "confidence": "none",
            "alternatives": [],
            "error": "No translation found"
        }
        
    def identify_sound_patterns(self, word: str) -> Dict:
        """
        Identify sound patterns in a word.
        """
        word = word.lower().strip()
        
        # Analyze syllables
        syllables = self._analyze_syllables(word)
        
        # Identify sound patterns based on the dictionary's patterns
        patterns = []
        for pattern in self.sound_patterns:
            if pattern["woccon"] in word:
                patterns.append({
                    "woccon": pattern["woccon"],
                    "catawba": pattern["catawba"],
                    "position": word.index(pattern["woccon"]),
                    "examples": pattern.get("examples", [])
                })
        
        # Analyze vowel harmony
        vowels = {'a', 'e', 'i', 'o', 'u'}
        vowel_counts = {v: word.count(v) for v in vowels}
        dominant_vowel = max(vowel_counts.items(), key=lambda x: x[1])[0] if vowel_counts else None
        
        return {
            "word": word,
            "syllables": syllables,
            "sound_patterns": patterns,
            "dominant_vowel": dominant_vowel,
            "vowel_distribution": vowel_counts
        }

    def _analyze_syllables(self, word: str) -> List[str]:
        """
        Perform simple syllable analysis of a Woccon word.
        """
        word = word.lower().replace('-', '')
        
        # Define vowels in Woccon
        vowels = {'a', 'e', 'i', 'o', 'u'}
        
        # Handle common digraphs
        word = word.replace('au', 'A').replace('oo', 'O').replace('ee', 'E').replace('ai', 'I')
        
        syllables = []
        current_syllable = ""
        
        for i, char in enumerate(word):
            current_syllable += char
            
            # If this is a vowel and not the last character
            if (char in vowels or char in {'A', 'O', 'E', 'I'}) and i < len(word) - 1:
                # If the next character is a consonant, end the syllable
                if word[i+1] not in vowels and word[i+1] not in {'A', 'O', 'E', 'I'}:
                    # Unless there's another consonant after that (consonant cluster)
                    if i < len(word) - 2 and word[i+2] not in vowels and word[i+2] not in {'A', 'O', 'E', 'I'}:
                        syllables.append(current_syllable)
                        current_syllable = ""
                    # Or it's the end of the word
                    elif i == len(word) - 2:
                        current_syllable += word[i+1]
                        syllables.append(current_syllable)
                        current_syllable = ""
                        break
        
        # Add any remaining syllable
        if current_syllable:
            syllables.append(current_syllable)
        
        # Convert digraph placeholders back
        result = []
        for syllable in syllables:
            syllable = syllable.replace('A', 'au').replace('O', 'oo').replace('E', 'ee').replace('I', 'ai')
            result.append(syllable)
        
        return result

    def _initialize_phonology(self):
        """Initialize phonological systems including vowel distinctions"""
        # Short oral vowels: i, e, a, u
        self.short_oral_vowels = {'i', 'e', 'a', 'u'}
        
        # Long oral vowels: i:, e:, a:, u:
        self.long_oral_vowels = {'i:', 'e:', 'a:', 'u:'}
        
        # Nasal vowels: ĩ, ẽ, ã, ũ
        self.nasal_vowels = {'ĩ', 'ẽ', 'ã', 'ũ'}
        
        # Consonants with special behavior
        self.consonants = {
            'p': {'features': 'bilabial stop', 'voicing': False},
            't': {'features': 'alveolar stop', 'voicing': False},
            'k': {'features': 'velar stop', 'voicing': False},
            'č': {'features': 'palatal affricate', 'voicing': False},
            's': {'features': 'alveolar fricative', 'voicing': False},
            'h': {'features': 'glottal fricative', 'voicing': False},
            'm': {'features': 'bilabial nasal', 'voicing': True},
            'n': {'features': 'alveolar nasal', 'voicing': True},
            'r': {'features': 'liquid', 'voicing': True},
            'w': {'features': 'labial-velar approximant', 'voicing': True},
            'y': {'features': 'palatal approximant', 'voicing': True}
        }

def test_system():

    """Test the Woccon analysis system"""
    woccon = WocconT5()
    
    print("\n=== Word Analysis Examples ===")
    test_words = [
        ("yawowa", "rain - water root, no suffix claimed"),
        ("yauh-he", "Indians - 'person-genuine', no path root or -he suffix"),
        ("wattape", "gourd/bottle - one word, no pieces"),
        ("yopoonitsa", "box - tree plus an unidentified piece"),
        ("roo-iune", "blankets - opening piece roo- on a made thing")
    ]
    
    for word, note in test_words:
        print(f"\nAnalyzing '{word}' ({note}):")
        
        # Get meaning if available
        entry = woccon.lookup_word(word, "woc_to_eng")
        if entry:
            print(f"Meaning: {entry['english']}")
        
        # Get full analysis
        analysis = woccon.analyze_word(word)
        
        # Show morphological analysis
        print("\nMorphological Analysis:")
        
        # Show affixes first
        if analysis["affixes"]:
            print("Affixes Found:")
            for affix in sorted(analysis["affixes"], key=lambda x: x["position"]):
                confidence = affix.get('confidence', 'medium')
                print(f"- {affix['type'].capitalize()} '{affix['form']}' = {affix['function']} ({confidence} confidence)")
                if affix.get("semantic_type"):
                    print(f"  Type: {affix['semantic_type'].replace('_', ' ').title()}")
                if affix.get("examples"):
                    print("  Examples:")
                    for ex in affix["examples"]:
                        print(f"  - {ex}")
            print()  # Add spacing

        # Show roots
        if analysis["roots"]:
            print("Roots Found:")
            for root_info in analysis["roots"]:
                confidence = f"{root_info['match_type']} ({root_info['confidence']} confidence)"
                print(f"- Found {confidence} '{root_info['root']}' meaning '{root_info['meaning']}'")
                if root_info.get("note"):
                    print(f"  Note: {root_info['note']}")
                if root_info["derivatives"]:
                    print("  Known derivatives:")
                    for deriv in root_info["derivatives"]:
                        print(f"  - {deriv}")
        
        # Show sound correspondences
        if analysis["sound_links"]:
            print("\nSound Correspondences:")
            for link in sorted(analysis["sound_links"], key=lambda x: x.get("position", 0)):
                print(f"- Woccon '{link['woccon']}' corresponds to Catawba '{link['catawba']}'")
                if link.get("examples"):
                    print("  Examples:")
                    for ex in link["examples"]:
                        print(f"  - {ex}")
        
        # Show semantic groupings
        if analysis.get("semantic_groups"):
            print("\nSemantic Groups:")
            # Sort groups by name and make sure words within groups are sorted
            for group_name, words in sorted(analysis["semantic_groups"].items()):
                if words:  # Only show non-empty groups
                    print(f"\n{group_name.replace('_', ' ').title()}:")
                    sorted_words = sorted(words, key=lambda x: x["english"])
                    for word in sorted_words:
                        print(f"- {word['woccon']} = {word['english']}")
        
        # Show all related words by part of speech
        if analysis.get("related_words"):
            print("\nAll Related Words:")
            words_by_pos = {}
            for word_tuple in analysis["related_words"]:
                woc, eng, pos = word_tuple
                if pos not in words_by_pos:
                    words_by_pos[pos] = []
                words_by_pos[pos].append({"woccon": woc, "english": eng, "pos": pos})
            
            # Sort parts of speech and words within each part of speech
            for pos, words in sorted(words_by_pos.items()):
                print(f"\n{pos.capitalize()}s:")
                sorted_words = sorted(words, key=lambda x: x["woccon"])
                for word in sorted_words:
                    print(f"- {word['woccon']} = {word['english']}")

if __name__ == "__main__":
    w = WocconT5()
    print(w.lookup_word("water"))
    #test_system()
