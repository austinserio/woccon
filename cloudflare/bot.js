// Offline Messenger bot for WocconWaker, used by failover-worker.js while UIC is down.
//
// A port of the live bot's reply path, kept as close to the Python as possible:
//   app.py process_message           welcome, help, pronunciation, reply, sending
//   messenger_pronunciation.py       "how do you pronounce X" (+ audio, "variants")
//   woccon_llama_integration.py      lexicon lookup, retrieval, prompt, verification
//   woccon_orthographic_validator.py / woccon_guard_rail.py   the fact-check wrapper
//   llm_client.py _foundry_chat      the same Azure Foundry model and settings
//   messenger_integration.py         message splitting, quick replies, audio upload
// Data, prompts and model settings come from bot.json, written by
// scripts/export_public_copy.py from the Python code itself. Lessons need the server's session
// state, so they answer with a short "not while offline" note instead.
// scripts/check_bot_port.py compares this file's output with the Python's.

const GRAPH = "https://graph.facebook.com/v18.0/me/messages";
const CTX_TURNS = 6;
const HISTORY_MAX = CTX_TURNS * 2 + 2;
const STATE_TTL_S = 6 * 3600;

export const OFFLINE_LESSON_TEXT =
  "Lessons need Woccon's main server, which is offline right now. You can still ask me about " +
  "Woccon words, their meanings and how to pronounce them, and lessons will be back when the server is.";

// ---------------------------------------------------------------- data

let cache = null;

export async function loadBot(env, origin) {
  if (cache && cache.at > Date.now() - 10 * 60 * 1000) return cache.bot;
  const res = await env.ASSETS.fetch(new URL("/_copy/bot.json", origin));
  if (!res.ok) return null;
  const bot = prepare(await res.json());
  cache = { bot, at: Date.now() };
  return bot;
}

// Pronunciation answers live in their own file, loaded only for pronunciation questions.
export async function loadPron(env, bot, origin) {
  if (bot.pron) return true;
  const res = await env.ASSETS.fetch(new URL("/_copy/bot-pron.json", origin));
  if (!res.ok) return false;
  const p = await res.json();
  bot.pq = p.pq;
  bot.pron = p.pron;
  return true;
}

// The exporter precomputed the retrieval index and gloss words with the Python tokenizer, so
// this does no per-chunk work (the free plan allows 10 ms of CPU per request).
export function prepare(raw, pronRaw = null) {
  const bot = { ...raw };
  bot.documentedSet = new Set(raw.documented);
  bot.documentedLetters = new Set(raw.documented.map(letters).filter(Boolean));
  const idfValues = Object.values(raw.idf);
  bot.defaultIdf = idfValues.length ? Math.max(...idfValues) : 1.0; // max(idf.values(), default=1.0)
  bot.lexIndex = new Map(raw.lexicon.map((e, i) => [e, i]));
  if (pronRaw) {
    bot.pq = pronRaw.pq;
    bot.pron = pronRaw.pron;
  }
  return bot;
}

// ---------------------------------------------------------------- python helpers

function pyStrip(s, chars) {
  if (chars === undefined) return s.replace(/^\s+|\s+$/g, "");
  let a = 0;
  let b = s.length;
  while (a < b && chars.includes(s[a])) a++;
  while (b > a && chars.includes(s[b - 1])) b--;
  return s.slice(a, b);
}

function pySplit(s) {
  const t = s.trim();
  return t ? t.split(/\s+/) : [];
}

// ---------------------------------------------------------------- retrieval

const QUERY_STOPWORDS = new Set([
  "a", "an", "the", "is", "are", "was", "were", "be", "of", "for", "to", "in", "on", "and", "or",
  "what", "whats", "which", "who", "how", "do", "does", "did", "you", "your", "i", "me", "my",
  "we", "us", "it", "its", "s", "can", "could", "would", "please", "tell", "say", "said", "saying",
  "word", "words", "woccon", "language", "english", "translate", "translation", "mean", "means",
  "meaning", "called", "call", "know", "there", "this", "that", "with", "about", "from", "by",
  "as", "at", "give", "show", "find", "any", "some", "if", "have", "has", "had",
]);
const GLOSS_MATCH_BONUS = 10.0;
const COMMUNITY_TIEBREAK = 0.5;
const STRONG_MATCH_SCORE = 1.0;

export function words(text) {
  return (text || "").toLowerCase().match(/[a-z]+/g) || [];
}

export function stem(w) {
  if (w.length > 4 && ["xes", "ches", "shes", "sses"].some((s) => w.endsWith(s))) return w.slice(0, -2);
  if (w.length > 3 && w.endsWith("s") && !w.endsWith("ss")) return w.slice(0, -1);
  return w;
}

export function rankChunks(bot, query) {
  const tokens = new Set(words(query));
  let content = new Set([...tokens].filter((t) => !QUERY_STOPWORDS.has(t)));
  if (!content.size) content = tokens;
  if (!content.size) return bot.chunks.map((c) => [0.0, c]);
  const n = bot.chunks.length;
  const scores = new Float64Array(n);
  const asked = new Set([...content].map(stem));
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  for (const t of content) {
    const weight = own(bot.idf, t) ? bot.idf[t] : bot.defaultIdf;
    const withWord = new Set(own(bot.index, t) ? bot.index[t] : []);
    for (const i of withWord) scores[i] += weight;
    const st = stem(t);
    for (const i of own(bot.stem_index, st) ? bot.stem_index[st] : []) {
      if (!withWord.has(i)) scores[i] += 0.5 * weight; // plural form (fox ~ foxes)
    }
  }
  const scored = new Array(n);
  for (let i = 0; i < n; i++) {
    let score = scores[i];
    if (score > 0) {
      const gloss = bot.chunk_gloss[i];
      if (gloss !== null) {
        let overlap = 0;
        for (const g of gloss) if (asked.has(g)) overlap++;
        if (overlap) score += (GLOSS_MATCH_BONUS * overlap) / Math.max(gloss.length, asked.size);
      }
      if (bot.chunks[i].includes("[Community]")) score += COMMUNITY_TIEBREAK;
    }
    scored[i] = [score, bot.chunks[i]];
  }
  return scored.sort((a, b) => b[0] - a[0]);
}

export function retrieve(bot, query, k = 12) {
  const tokens = new Set(words(query));
  const scored = rankChunks(bot, query);
  const relevant = scored.slice(0, k).filter(([s]) => s > 0).map(([, c]) => c);
  let strong = scored.length > 0 && scored[0][0] >= STRONG_MATCH_SCORE;
  if (!strong) {
    outer: for (const token of tokens) {
      for (const dw of bot.documented) {
        if (dw.toLowerCase().includes(token)) {
          strong = true;
          break outer;
        }
      }
      for (const doc of relevant) {
        if (doc.toLowerCase().includes(`english: ${token}`)) {
          strong = true;
          break outer;
        }
      }
    }
  }
  return [relevant, strong];
}

// ---------------------------------------------------------------- lexicon lookup

// The same as word_answers.py: change both, and check them with scripts/check_bot_port.py.
const WORD_REQUEST_PATTERNS = [
  /\b(?:word|term|name)\s+for\s+(.+)$/,
  /\bhow\s+(?:do|would|can|could|did|does)\s+(?:you|i|we|they|one|someone)\s+say\s+(.+)$/,
  /\bhow\s+to\s+say\s+(.+)$/,
  /\b(?:translate|say)\s+(.+?)\s+(?:in|into|to)\s+woccon$/,
  /^(?:what(?:'s|s| is| was)\s+)(.+?)\s+in\s+(?:the\s+)?woccon(?:\s+language)?$/,
];
const IN_WOCCON_END = /\s+in\s+(?:the\s+)?woccon(?:\s+language)?$/;
const NOT_A_WORD_TARGET =
  /\b(grammar|suffix|suffixes|prefix|prefixes|sound|sounds|phonem\w*|morphem\w*|structure|verbs?|nouns?|plurals?|tenses?|sentences?|order|spelling|pronunciation|history|(?<!^our )language)\b/;
const COURTESY = /(?:[,.!?]\s*(?:thanks|thank you)|[\s,.!?]+(?:please|pls))$/;
const MEANING_PATTERNS = [
  /\bwhat\s+does\s+(.+?)\s+mean(?:\s+in\s+english)?$/,
  /\b(?:what\s+is\s+the\s+)?meaning\s+of\s+(.+)$/,
  /^what(?:'s|s| is)\s+(.+?)\s+in\s+english$/,
  /\btranslate\s+(.+?)\s+(?:in|into|to)\s+english$/,
];
const POINTS_BACK = new Set(["all that", "all this", "he", "it", "one of them", "she", "that", "them", "these", "they", "this", "those"]);
const OTHER_LANGUAGE = /\b(woccon|catawba|esaw|saraw|siouan|catawban|tutelo|tuscarora|lawson|spanish|english)\b/;
const SMALL_TALK = new Set(["all", "alone", "are you good", "bye", "come along", "good", "goodbye", "great", "hello", "hey", "hi", "more", "next", "no", "ok", "okay", "skip", "stop", "thank you", "thanks", "yes"]);

function tidy(text) {
  return pyStrip(pyStrip(text.toLowerCase()), "?!. ").replace(/\u2019/g, "'").replace(/[\u201c\u201d]/g, '"');
}

export function extractWordRequest(text) {
  const t = tidy(text);
  for (const pat of WORD_REQUEST_PATTERNS) {
    const m = t.match(pat);
    if (!m) continue;
    let target = m[1].replace(COURTESY, "").replace(IN_WOCCON_END, "");
    target = pyStrip(target.replace(/^(?:an?|the)\s+/, ""), " '\"?!.,");
    if (!target || pySplit(target).length > 4 || NOT_A_WORD_TARGET.test(target) || /[?!.;]\s/.test(target)) return null;
    return target;
  }
  return null;
}

export function extractMeaningRequest(text) {
  const t = tidy(text);
  for (const pat of MEANING_PATTERNS) {
    const m = t.match(pat);
    if (m) {
      let form = pyStrip(m[1], " '\"");
      form = pyStrip(form.replace(/^(?:the\s+)?(?:woccon\s+)?(?:word\s+)?/, ""), " '\"");
      if (form && pySplit(form).length <= 4 && !POINTS_BACK.has(form)) return form;
    }
  }
  return null;
}

export function letters(s) {
  return (s || "").toLowerCase().replace(/[^a-z]/g, "");
}

function keyWords(text) {
  const all = [...new Set(words(text).map(stem))].sort();
  const rest = all.filter((w) => !QUERY_STOPWORDS.has(w));
  return rest.length ? rest : all;
}

function stableSort(arr, key) {
  return arr
    .map((v, i) => [key(v), i, v])
    .sort((a, b) => {
      for (let j = 0; j < a[0].length; j++) {
        if (a[0][j] < b[0][j]) return -1;
        if (a[0][j] > b[0][j]) return 1;
      }
      return a[1] - b[1];
    })
    .map((x) => x[2]);
}

const standard = (e) => e.source[0] === 0; // English-Woccon, the corrected list, and Rebecca Fecher's additions to it
const sentence = (text) => /\b(?:i|you|we|we're|it's|it is|my name)\b/.test((text || "").toLowerCase().replace(/\u2019/g, "'"));
// A sentence or a beginning or ending, when a word was asked for: "Are you afraid?" is no answer to "afraid".
function anotherKind(e, target) {
  const form = (e.woccon || "").trim();
  return sentence(e.english) !== sentence(target) || form.startsWith("-") || form.endsWith("-");
}

function group(found, order, key) {
  const out = new Map();
  for (const [, e] of found.length > 1 ? stableSort(found, order) : found) {
    if (letters(e.woccon) && !out.has(key(e))) out.set(key(e), e);
  }
  return [...out.values()];
}

function ranked(bot, found, target) {
  if (found.length > 1) bot.usedSpellings ||= new Set(bot.lexicon.filter(standard).map((e) => letters(e.woccon)));
  return group(found, ([tier, e]) => [anotherKind(e, target) ? 1 : 0, standard(e) ? 0 : 1, tier, e.source[1].includes("additions") ? 0 : 1, bot.usedSpellings.has(letters(e.woccon)) ? 0 : 1, e.source[0],
    e.is_base_entry ? 0 : 1, e.pronunciation ? 0 : 1], (e) => letters(e.woccon));
}

export function findMatches(bot, target) {
  const asked = keyWords(target);
  const id = asked.join(" ");
  const exact = [];
  const partial = [];
  if (asked.length) {
    bot.lexicon.forEach((e, i) => {
      if (!e.woccon) return;
      const keys = bot.lex_gloss[i];
      const at = keys.findIndex((k) => k.join(" ") === id);
      if (at >= 0 && sentence(e.english) && !sentence(target)) partial.push([0, e]);
      else if (at >= 0) exact.push([at > 0 && e.english.includes("(") ? 1 : 0, e]);
      else if (asked.every((w) => keys[0].includes(w))) partial.push([0, e]);
    });
  }
  return [ranked(bot, exact, target), ranked(bot, partial, target)];
}

function findMeanings(bot, form) {
  const key = letters(form);
  let hits = bot.lexicon.filter((e) => key && letters(e.woccon) === key);
  const same = hits.length > 0;
  if (!same && key.length >= 4) {
    hits = bot.lexicon.filter((e) => {
      const l = letters(e.woccon);
      return l && Math.abs(l.length - key.length) <= 2 && (l.includes(key) || key.includes(l));
    });
  }
  if (same && hits.some(standard)) hits = hits.filter(standard);
  return [group(hits.map((e) => [0, e]), ([, e]) => [e.source[0], e.is_base_entry ? 0 : 1, e.pronunciation ? 0 : 1], (e) => letters(e.woccon) + "|" + keyWords(e.english || "").join(" ")), same];
}

const listed = (e) => e.source[1];

function glossNote(e, target) {
  const english = (e.english || "").trim();
  return keyWords(english).join(" ") === keyWords(target).join(" ") && sentence(english) === sentence(target) ? "" : ` (listed as \u201c${english}\u201d)`;
}

function sayWord(target, exact) {
  const first = exact[0];
  const others = exact.slice(1).filter(standard).slice(0, 3);
  const guide = first.guide;
  let text = `The Woccon word for \u201c${target}\u201d is **${first.woccon}**${glossNote(first, target)}`;
  text += guide ? `, pronounced ${guide}.\n` : ".\n";
  text += `Listed in: ${listed(first)}.`;
  if (others.length) text += "\n\nThe community lists also have:\n" + others.map((e) => `\u2022 ${e.woccon}${glossNote(e, target)}`).join("\n");
  return text;
}

function meaningLines(entries, show = 5) {
  const lines = entries.slice(0, show).map((e) => `\u2022 **${e.woccon}**: \u201c${(e.english || "").trim()}\u201d, from ${listed(e)}`);
  if (entries.length > show) lines.push(`\u2022 and ${entries.length - show} more in the Dictionary`);
  return lines.join("\n");
}

function sayMeaning(bot, form, entries, same) {
  if (!same) return `I don\u2019t find \u201c${form}\u201d in the dictionary. The closest spellings:\n` + meaningLines(entries);
  const guide = entries[0].guide;
  const said = guide ? `\nPronounced ${guide}.` : "";
  const e = entries[0];
  if (entries.length === 1) {
    const asked = listed(e).includes("older version") ? e.english.replace(/\([^)]*\)/g, "") : e.english;
    const best = findMatches(bot, asked)[0][0];
    const other = best && letters(best.woccon) !== letters(e.woccon) ? `\n\nThe form to use is **${best.woccon}**, from ${listed(best)}.` : "";
    return `**${e.woccon}** means \u201c${e.english.trim()}\u201d.${said}\nListed in: ${listed(e)}.${other}`;
  }
  return `**${e.woccon}** has more than one meaning in the dictionary:\n` + meaningLines(entries) + said;
}

function contextLine(e) {
  let line = `LEXICON LOOKUP (authoritative, quote this form exactly): English "${e.english}" = Woccon "${e.woccon}"`;
  if (e.pronunciation) line += ` | community pronunciation guide: ${e.pronunciation}`;
  return line + ` | source: ${listed(e)}`;
}

// { answer } is the finished reply; without one the model answers, given { context }.
export function lookUp(bot, text) {
  let target = extractWordRequest(text);
  const bare = tidy(text);
  if (!target && !SMALL_TALK.has(bare) && pySplit(bare).length <= 4 && !words(bare).some((w) => QUERY_STOPWORDS.has(w))) {
    if (findMatches(bot, bare)[0].length) target = bare;
  }
  if (target) {
    const [exact, partial] = findMatches(bot, target);
    const found = { kind: "word", target, entries: exact, answer: null };
    const openEnded = POINTS_BACK.has(target) || OTHER_LANGUAGE.test(target);
    const parts = target.split(/\s*(?:,|\/|&|\band\b|\bor\b)\s*/).filter(Boolean);
    const each = !exact.length && parts.length > 1 ? parts.map((p) => [p, findMatches(bot, p)[0]]) : [];
    if (exact.length) {
      found.context = exact.slice(0, 4).map(contextLine);
      found.answer = sayWord(target, exact);
    } else if (each.some(([, m]) => m.length)) {
      found.entries = each.filter(([, m]) => m.length).map(([, m]) => m[0]);
      found.context = found.entries.map(contextLine);
      found.answer = each
        .map(([p, m]) => (m.length ? sayWord(p, m.slice(0, 1)) : `I don\u2019t find a Woccon word for \u201c${p}\u201d in the dictionary.`))
        .join("\n\n");
    } else if (partial.length) {
      found.context = [`LEXICON LOOKUP: no entry for "${target}" on its own; documented entries that include it follow.`]
        .concat(partial.slice(0, 5).map(contextLine));
      if (!openEnded) {
        found.answer = `I don\u2019t find a word for \u201c${target}\u201d on its own. These entries include it:\n` + meaningLines(partial);
      }
    } else {
      found.context = [
        `LEXICON LOOKUP: there is NO documented Woccon word for "${target}" in Lawson's 1709 list ` +
          `or the community word lists. Say so plainly. Do not suggest, reconstruct or invent a Woccon form for it.`,
      ];
      if (!openEnded && !WORD_REQUEST_PATTERNS.at(-1).test(bare)) {
        found.answer =
          `I don\u2019t find a Woccon word for \u201c${target}\u201d in the community word lists ` +
          `or the dictionary\u2019s other sources. It may be listed under another English word, so try one with a similar meaning.`;
      }
    }
    return found;
  }
  const form = extractMeaningRequest(text);
  if (!form) return null;
  const [entries, same] = findMeanings(bot, form);
  return {
    kind: "meaning", target: form, entries,
    answer: entries.length ? sayMeaning(bot, form, entries, same) : null,
    context: entries.length
      ? entries.slice(0, 4).map(contextLine)
      : [`LEXICON LOOKUP: "${form}" is NOT a documented Woccon word. Say so plainly and do not guess a meaning for it.`],
  };
}

// ---------------------------------------------------------------- verification

const FORM = `["'\u201c\u2018*]*([A-Za-z][A-Za-z\\-\u00b7'\u2019]*(?:[ ][A-Za-z][A-Za-z\\-\u00b7'\u2019]*){0,2}?)["'\u201d\u2019*]*`;
const FORM_END = `(?=\\s*(?:[.,;:!?)(\u2014]|$|\\s(?:in|which|and|from|or|meaning|pronounced|according|but|for)\\b))`;
const CLAIM_PATTERNS = [
  new RegExp(`\\b(?:word|term)\\s+for\\s+["'\u201c\u2018]?[^"'\u201d\u2019.,;]{1,40}?["'\u201d\u2019]?\\s+(?:is|was|would\\s+be)\\s+` + FORM + FORM_END, "gi"),
  new RegExp(`\\bin\\s+woccon,?\\s+(?:is|was)\\s+` + FORM + FORM_END, "gi"),
  new RegExp(`\\bwoccon\\s+(?:(?:word|term)\\s+|is\\s+)["'\u201c\u2018*]+([A-Za-z][A-Za-z\\-\u00b7'\u2019 ]{1,40}?)["'\u201d\u2019*]+`, "gi"),
  new RegExp(`\\b(?:called|is)\\s+` + FORM + `\\s+in\\s+woccon\\b`, "gi"),
];
const NOT_A_FORM = new Set(["not", "unknown", "unclear", "uncertain", "undocumented", "missing", "none", "a", "an",
  "the", "no", "documented", "recorded", "attested", "unavailable", "lost", "pronounced",
  "preserved", "kept", "used", "based", "related", "similar", "different", "identical", "long", "short", "nasal", "plain"]);
const BEFORE_A_FORM = /^(?:written|spelled|listed|given|recorded)\s+(?:as|like)\s+/i; // "the word for dog is written as ..."
const REFUSAL =
  /\b(not (?:a )?(?:documented|recorded|attested|in the)|isn't (?:a )?(?:documented|in)|no documented|don't have|do not have|undocumented|not found|couldn't find|could not find)\b/i;
const VOCAB_QUESTION = /\b(words?|vocabulary|vocab|say|called|names?|terms?|list)\b/i;
const LIST_ITEM = /^\s*(?:\d+[.)]|[-*\u2022])\s+(.+?)\s*$/;

export function filterVocabularyList(text, documented, question) {
  if (!VOCAB_QUESTION.test(question || "")) return text;
  const kept = [];
  let dropped = 0;
  for (const line of (text || "").split("\n")) {
    const m = line.match(LIST_ITEM);
    if (!m || !/[-\u2013\u2014:(]/.test(m[1])) {
      kept.push(line);
      continue;
    }
    const tokens = m[1].match(/[A-Za-z\u00c0-\u024f\-'\u00b7]+/g) || [];
    const keys = new Set();
    for (const n of [1, 2, 3]) {
      for (let i = 0; i < tokens.length - n + 1; i++) keys.add(letters(tokens.slice(i, i + n).join("")));
    }
    if ([...keys].some((k) => k.length >= 3 && documented.has(k))) kept.push(line);
    else dropped++;
  }
  let out = kept.join("\n");
  if (dropped) {
    out = out.replace(/\s+$/, "") +
      `\n\n(I left out ${dropped} item${dropped > 1 ? "s" : ""} that ${dropped > 1 ? "are" : "is"} not in the documented vocabulary.)`;
  }
  return out;
}

export function stripInternalMarkers(text) {
  let t = text || "";
  t = t.replace(/^[ \t]*(?:\[Community\][ \t]*)?(?:Woccon|Grammar|Cultural|Classification)\s*:[^\n]*\|[^\n]*\n?/gim, "");
  t = t.replace(/^[ \t]*English\s+"[^"\n]*"\s*=\s*Woccon\s+"[^"\n]*"[^\n]*\n?/gim, "");
  t = t.replace(/^[ \t]*LEXICON LOOKUP(?:\s*\([^)]*\))?\s*:?[ \t]*$\n?/gim, "");
  t = t.replace(/LEXICON LOOKUP(?:\s*\([^)]*\))?\s*:\s*/g, "");
  t = t.replace(/[ \t]*\[Community\]/g, "");
  t = t.replace(/\n{3,}/g, "\n\n");
  return t.trim();
}

export function extractClaimedForms(text) {
  const found = [];
  for (const pat of CLAIM_PATTERNS) {
    pat.lastIndex = 0;
    for (const m of (text || "").matchAll(pat)) {
      const around = " '\"*\u201c\u201d\u2018\u2019";
      const cand = pyStrip(pyStrip(m[1] || "", around).replace(BEFORE_A_FORM, ""), around);
      if (!cand || NOT_A_FORM.has(pySplit(cand)[0].toLowerCase())) continue;
      found.push(cand);
    }
  }
  return found;
}

const STANDARD_CORRECTION =
  "Woccon belongs to the Eastern Siouan language family and is most closely related to Catawba " +
  "as part of the Coastal Catawban branch. This is documented in John Lawson's 1709 records " +
  "from the North Carolina coastal plain.";
const CORRECT_CONTRAST =
  /\b(not|never|unlike|rather\s+than|distinct\s+from|instead\s+of|as\s+opposed\s+to|contrary\s+to|no\s+|none\s+of|different\s+from)\s+/i;
const INCORRECT_CLASSIFICATIONS = [
  [/\b(?:woccon|the woccon language)(.{0,50}?)\b(?:eastern\s+)?algonquian\b/i, "Woccon is Eastern Siouan, not Algonquian"],
  [/\b(?:woccon|the woccon language)(.{0,50}?)\btuscarora\s+confederacy\b/i, "Woccon was not part of the Tuscarora Confederacy"],
  [/\bwoccon(.{0,50}?)\biroquoian\b/i, "Woccon is Eastern Siouan, not Iroquoian"],
  [/\bwoccon(.{0,50}?)\bmuskogean\b/i, "Woccon is Eastern Siouan, not Muskogean"],
  [/\bwoccon(.{0,50}?)\balgic\b/i, "Woccon is Eastern Siouan, not Algic"],
];

export function verifyClassification(text) {
  for (const [pattern, correction] of INCORRECT_CLASSIFICATIONS) {
    const m = text.match(pattern);
    if (!m) continue;
    const between = m[1] || "";
    if (CORRECT_CONTRAST.test(between)) continue;
    return `I need to correct that classification. ${correction}. ${STANDARD_CORRECTION}`;
  }
  return text;
}

export function verifyWordClaimsOnly(bot, text, question = "") {
  text = verifyClassification(text);
  const documented = bot.documentedLetters;
  const askedForms = new Set(((question || "").match(/[A-Za-z\-'\u00b7]+/g) || []).map(letters));
  const refusing = REFUSAL.test(text);
  text = filterVocabularyList(text, documented, question);
  for (const candidate of extractClaimedForms(text)) {
    const key = letters(candidate);
    if (key.length <= 2 || documented.has(key)) continue;
    if (refusing && askedForms.has(key)) continue;
    if ([...documented].some((d) => Math.abs(key.length - d.length) <= 2 && (d.includes(key) || key.includes(d)))) continue;
    return (
      `I don't have \u201c${candidate}\u201d in the documented Woccon vocabulary, so I can't ` +
      `give it as a Woccon word. The vocabulary I use comes from Lawson's 1709 list and the ` +
      `community word lists. Ask me for a specific word and I'll tell you whether it's ` +
      `documented.`
    );
  }
  return text;
}

const COMMON_ENGLISH = new Set(["the", "and", "for", "is", "of", "to", "in", "a", "an", "this", "that",
  "have", "has", "had", "with", "from", "they", "them", "their", "there",
  "where", "when", "what", "how", "why", "who", "can", "could", "would",
  "should", "will", "are", "was", "were", "been", "being", "do", "does", "did"]);
const SPECULATION_PATTERNS = [
  /\b(might|could|possibly|likely|probably|perhaps|maybe|it's possible|may have|would have)\b/i,
  /\b(if we were to|if they had|it's unlikely|it's likely)\b/i,
  /\b(this suggests|this indicates|this implies)\b/i,
  /\b(native to|not native to|region where.*lived)\b/i,
  /\b(phonological process|nasalization.*corresponds)\b/i,
];

export function strictVerify(bot, text, hasStrongMatch, isWordRequest) {
  text = verifyClassification(text);
  const low = text.toLowerCase();
  if (["i don't know", "not in the dictionary", "not enough information", "can't find", "no information",
    "not documented", "unfortunately", "isn't in", "word list", "lawson's"].some((m) => low.includes(m))) return text;
  const claims = /(?:woccon (?:word|term) (?:for .+ )?is ['"]([a-z\-]+)['"]|woccon is ['"]([a-z\-]+)['"]|in woccon,? ['"]([a-z\-]+)['"]|the woccon (?:word )?['"]([a-z\-]+)['"])/gi;
  for (const m of text.matchAll(claims)) {
    const candidate = (m.slice(1).find((g) => g !== undefined) || "").toLowerCase();
    if (candidate.length <= 2 || COMMON_ENGLISH.has(candidate)) continue;
    if (!bot.documentedSet.has(candidate)) {
      let close = false;
      for (const dw of bot.documented) {
        if (Math.abs(candidate.length - dw.length) <= 2 && (dw.includes(candidate) || candidate.includes(dw))) {
          close = true;
          break;
        }
      }
      if (!close) {
        return (
          `I don't have information about the word '${candidate}' in the documented Woccon vocabulary. ` +
          `The documented Woccon language contains 143 attested words from John Lawson's 1709 word list. ` +
          `I can help you explore what words are actually documented, or provide information about ` +
          `Woccon grammar patterns and cultural context instead.`
        );
      }
    }
  }
  if (SPECULATION_PATTERNS.some((p) => p.test(text))) {
    return (
      `I don't have documented information about that specific word in John Lawson's 1709 Woccon word list. ` +
      `The documented vocabulary contains 143 attested words. ` +
      `I can help you explore what words are actually documented, or provide information about ` +
      `documented Woccon grammar patterns and cultural context instead.`
    );
  }
  const grammarClaims = /woccon (has|uses|follows|contains|includes).*?(suffix|prefix|rule|pattern|grammar)/gi;
  for (const _ of text.matchAll(grammarClaims)) {
    if (!hasStrongMatch) {
      const warning = "\n\n\u26a0\ufe0f Note: This analysis is based on limited documented material. " +
        "Some grammatical patterns may be reconstructed or speculative.";
      if (!text.includes(warning)) text += warning;
    }
  }
  return text;
}

// woccon_orthographic_validator.enhanced_verify wraps _strict_verify.
const DIACRITIC = "[\u00e7\u0107\u0109\u010b\u010d\u0159\u0155\u0157\u0159\u015b\u015d\u015f\u0161\u0219\u1e8b\u1ef3\u0177\u1ef9\u0233\u0101\u0103\u0105\u0113\u0115\u0117\u0119\u011b\u012b\u012d\u012f\u0151\u014d\u0129\u0115\u1ebd\u00e3]";
const ENHANCED_CLAIMS = [
  new RegExp(`Woccon word (?:for|is) ['"]([a-zA-Z\\-${DIACRITIC}]+)['"]`, "i"),
  new RegExp(`in Woccon, ['"]([a-zA-Z\\-${DIACRITIC}]+)['"]`, "i"),
  new RegExp(`Woccon term ['"]([a-zA-Z\\-${DIACRITIC}]+)['"]`, "i"),
];

export function enhancedStrictVerify(bot, text, hasStrongMatch, isWordRequest) {
  const verified = strictVerify(bot, text, hasStrongMatch, isWordRequest);
  for (const p of ENHANCED_CLAIMS) {
    if (p.test(text)) {
      return (
        "\u26a0\ufe0f Note: The original Woccon transcription by John Lawson (1709) " +
        "does not use diacritical marks. Modern linguistic notation may use " +
        "special symbols, but these were not part of the original documentation.\n\n" + verified
      );
    }
  }
  return verified;
}

// woccon_guard_rail.WocconFactValidator.process_response, as applied by enhanced_reply.
export function factCheck(bot, text) {
  const v = bot.validator;
  if ([/cedilla/i, /macron/i, /breve/i, /diacritical mark/i, /special character/i, /accent mark/i, /tilde/i].some((p) => p.test(text))) {
    if (v.diacritic_invalid) return v.diacritic_response;
  }
  if ([/pronuncia/i, /sound/i, /phonem/i, /pronounce/i, /vocal/i, /consonant/i].some((p) => p.test(text))) {
    if (text.includes("\u00e7") || text.toLowerCase().includes("cedilla") || /soft[a-z\s]+(c|g|n)/i.test(text)) {
      return v.phonology_response;
    }
  }
  // validate_woccon_word_spelling can only flag forms with diacritics, which its own
  // [a-zA-Z-] patterns never capture, so it never changes a reply.
  if (/(gramm|pronunc|sound)/i.test(text)) return text + "\n\n";
  return text;
}

// ---------------------------------------------------------------- the reply

export function buildPrompt(bot, query, docs, history) {
  const p = bot.prompts;
  const system = docs.length ? p.docs.split(p.placeholder).join(docs.join("\n")) : p.nodocs;
  return [{ role: "system", content: system }, ...history.slice(-CTX_TURNS * 2), { role: "user", content: query }];
}

// Returns { text } or { lesson: true } or throws when the model can't be reached.
export async function reply(bot, text, history, llm) {
  const lower = text.toLowerCase().trim();
  if (lower === "i'd like to start a vocabulary lesson" || lower === "i'd like to start a grammar lesson") {
    return { lesson: true };
  }
  const lookup = lookUp(bot, text);
  if (lookup?.answer) {
    return { text: lookup.answer, word: lookup.kind === "word", history: [{ role: "user", content: text }, { role: "assistant", content: lookup.answer }] };
  }
  let [retrieved, strong] = retrieve(bot, text);
  if (lookup) {
    retrieved = lookup.context.concat(retrieved.filter((d) => !lookup.context.includes(d)));
    strong = strong || lookup.entries.length > 0;
  }
  let answer;
  if (retrieved.length) {
    const messages = buildPrompt(bot, text, retrieved, history);
    const raw = await llm(messages, bot.params[strong ? "documented" : "general"]);
    answer = verifyWordClaimsOnly(bot, raw, text);
    answer = stripInternalMarkers(answer);
    if (/\*?\*?LESSON_START:([a-zA-Z]+)\*?\*?/.test(answer)) {
      const kind = answer.match(/\*?\*?LESSON_START:([a-zA-Z]+)\*?\*?/)[1].toLowerCase();
      if (kind === "vocab" || kind === "grammar") return { lesson: true };
      answer = answer.replace(/\*?\*?LESSON_START:[a-zA-Z]+\*?\*?/g, "").trim();
    }
  } else {
    const messages = [{ role: "system", content: bot.prompts.general }, ...history.slice(-CTX_TURNS * 2), { role: "user", content: text }];
    const raw = await llm(messages, bot.params.general);
    answer = enhancedStrictVerify(bot, raw, false, false);
  }
  return { text: factCheck(bot, answer), history: [{ role: "user", content: text }, { role: "assistant", content: answer }] };
}

// ---------------------------------------------------------------- pronunciation

const PRONUNCIATION_PATTERNS = [
  /how\s+(?:do\s+(?:i|you|we)\s+)?pronounce\s+(.+?)[?.!]*$/i,
  /how\s+is\s+(.+?)\s+pronounced[?.!]*$/i,
  /how\s+to\s+pronounce\s+(.+?)[?.!]*$/i,
  /pronunciation\s+of\s+(.+?)[?.!]*$/i,
  /(?:what(?:'s|\s+is)\s+)?(?:the\s+)?pronunciation\s+(?:for|of)\s+(.+?)[?.!]*$/i,
  /^pronounce\s+(.+?)[?.!]*$/i,
];
const VARIANT_FOLLOWUP =
  /^\s*(?:variants|other\s+spellings?|show\s+variants|alt(?:ernate)?\s+spellings?|PRON_VARIANTS)\s*[?.!]*\s*$/i;

function cleanTarget(raw) {
  let s = pyStrip(pyStrip(raw || ""), "\"'\u201c\u201d\u2018\u2019");
  s = s.replace(/\s+/g, " ");
  s = s.replace(/\s+in\s+woccon\s*$/i, "").trim();
  return s;
}

export function parsePronunciationQuery(text) {
  const t = (text || "").trim();
  if (!t) return null;
  for (const p of PRONUNCIATION_PATTERNS) {
    const m = t.match(p);
    if (m) {
      const target = cleanTarget(m[1]);
      if (target && target.length <= 80) return target;
    }
  }
  return null;
}

export function parseVariantFollowup(text) {
  return VARIANT_FOLLOWUP.test((text || "").trim());
}

function preferEntry(bot, entries) {
  return stableSort(entries, (e) => {
    const w = (e.woccon || "").trim();
    return [
      e.is_base_entry ? 0 : 1,
      bot.pq[bot.lexIndex.get(e)],
      /^[\p{L}\p{N}_-]+$/u.test(w) ? 0 : 1,
      -w.length,
      w.toLowerCase(),
    ];
  })[0];
}

export function findLexiconEntry(bot, target) {
  target = cleanTarget(target);
  if (!target) return null;
  const tl = target.toLowerCase();
  const lex = bot.lexicon;
  let woc = lex.filter((e) => (e.woccon || "").toLowerCase() === tl);
  if (woc.length) return preferEntry(bot, woc);
  const [exact] = findMatches(bot, target); // the same choice as in the answer to "how do you say ..."
  if (exact.length) return exact[0];
  const engSub = lex.filter((e) => (e.english || "").toLowerCase().includes(tl));
  if (engSub.length === 1) return engSub[0];
  woc = lex.filter((e) => (e.woccon || "").toLowerCase().includes(tl));
  if (woc.length === 1) return woc[0];
  return null;
}

export function resolvePronunciation(bot, target) {
  const entry = findLexiconEntry(bot, target);
  if (!entry) return null;
  return bot.pron[bot.lexIndex.get(entry)] || null;
}

export function formatPronunciationText(r) {
  const woccon = r.woccon || "that word";
  const english = r.english || "";
  const variants = r.variants || [];
  let lines;
  if (r.pronunciation) {
    lines = [`\ud83d\udd0a **${woccon}**`];
    if (english) lines.push(`English: ${english}`);
    lines.push(`Pronunciation: ${r.display_guide || r.pronunciation}`);
    if (r.has_audio) lines.push("\nHere's a recording you can play.");
    else lines.push("\nI don't have a pre-recorded clip for this guide yet, but you can read the syllables above.");
  } else if (english) {
    lines = [`I know **${woccon}** (${english}) in the Woccon vocabulary, but there isn't a community pronunciation guide recorded for it yet.`];
  } else {
    lines = [`I know **${woccon}** in the Woccon vocabulary, but there isn't a pronunciation guide recorded for it yet.`];
  }
  if (variants.length) {
    const names = variants.filter((v) => v.woccon).map((v) => v.woccon).join(", ");
    lines.push(`\nOther spelling variants include ${names}. Tap **Other spellings** or reply "variants" for more.`);
  }
  return lines.join("\n");
}

export function formatVariantsFollowup(r) {
  const woccon = r.woccon || "that word";
  const english = r.english || "";
  const variants = r.variants || [];
  if (!variants.length) {
    const label = `**${woccon}**` + (english ? ` (${english})` : "");
    return `I don't have other spelling variants recorded for ${label}.`;
  }
  let head = "Other recorded spellings";
  if (english) head += ` for **${english}**`;
  head += ` (primary form **${woccon}**):`;
  const lines = [head, ""];
  for (const v of variants) {
    let line = `\u2022 **${v.woccon || "?"}**`;
    if (v.pronunciation) {
      line += ` \u2014 ${v.pronunciation}`;
      if (v.has_audio) line += " (has audio)";
    }
    if (v.note) line += `\n  _${v.note}_`;
    lines.push(line);
  }
  lines.push("");
  lines.push(`Default teaching form remains **${woccon}**.`);
  return lines.join("\n");
}

// messenger_pronunciation.word_question_audio: the recording that follows the reply to a word
// question ("how do I say dog"), only when the reply gives that documented form.
export function wordQuestionAudio(bot, question, replyText) {
  const found = lookUp(bot, question || "");
  if (!found || found.kind !== "word" || !found.entries.length) return null;
  const r = bot.pron[bot.lexIndex.get(found.entries[0])];
  if (!r || !r.has_audio || !letters(replyText).includes(letters(r.woccon))) return null;
  return r;
}

// ---------------------------------------------------------------- messenger

export function webhookMessages(data) {
  const qr = {
    VOCAB_LESSON: "I'd like to start a vocabulary lesson",
    GRAMMAR_LESSON: "I'd like to start a grammar lesson",
    HELLO_WOCCON: "How do you say hello in Woccon?",
    ABOUT_WOCCON: "Tell me about the Woccon language",
    YES: "yes",
    NO: "no",
    NO_LESSON: "No thanks, I don't want a lesson right now",
    PRON_VARIANTS: "variants",
  };
  const pb = {
    GET_STARTED: "Hello! I'm interested in learning about Woccon.",
    VOCAB_LESSON: "I'd like to start a vocabulary lesson",
    GRAMMAR_LESSON: "I'd like to start a grammar lesson",
    HELP: "What can you do? Show me available commands.",
    ABOUT_WOCCON: "Tell me about the Woccon language and its history.",
  };
  const out = [];
  if (data?.object !== "page") return out;
  for (const entry of data.entry || []) {
    for (const ev of entry.messaging || []) {
      const user = ev?.sender?.id;
      if (!user) continue;
      if (ev.message) {
        if (ev.message.is_echo) continue;
        if (ev.message.quick_reply && "payload" in ev.message.quick_reply) {
          const p = ev.message.quick_reply.payload;
          out.push({ user: String(user), text: qr[p] ?? p, source: "quick_reply" });
        } else if ("text" in ev.message) {
          out.push({ user: String(user), text: ev.message.text, source: "text" });
        }
      } else if (ev.postback && "payload" in ev.postback && pb[ev.postback.payload]) {
        out.push({ user: String(user), text: pb[ev.postback.payload], source: "postback" });
      }
    }
  }
  return out;
}

export function splitMessage(text, max = 1900) {
  if (text.length <= max) return [text];
  const parts = [];
  let rest = text;
  while (rest.length > max) {
    let split = max;
    const para = rest.lastIndexOf("\n\n", max - 2);
    if (para > max * 0.5) split = para + 2;
    else {
      const sent = rest.lastIndexOf(". ", max - 2);
      if (sent > max * 0.6) split = sent + 2;
      else {
        const line = rest.lastIndexOf("\n", max - 1);
        if (line > max * 0.7) split = line + 1;
        else {
          const word = rest.lastIndexOf(" ", max - 1);
          if (word > max * 0.8) split = word + 1;
        }
      }
    }
    parts.push(rest.slice(0, split).replace(/\s+$/, ""));
    rest = rest.slice(split).replace(/^\s+/, "");
  }
  if (rest) parts.push(rest);
  return parts;
}

export function messageParts(text) {
  if (text.length <= 2000) return [text];
  const parts = splitMessage(text);
  return parts.map((p, i) => {
    if (parts.length <= 1) return p;
    if (i === 0) return p + `\n\n\ud83d\udcc4 (Part ${i + 1}/${parts.length})`;
    if (i === parts.length - 1) return `\ud83d\udcc4 (Part ${i + 1}/${parts.length})\n\n` + p;
    return `\ud83d\udcc4 (Part ${i + 1}/${parts.length})\n\n` + p + "\n\n\ud83d\udcc4 (continued...)";
  });
}

async function graph(env, body) {
  const res = await fetch(`${GRAPH}?access_token=${encodeURIComponent(env.PAGE_ACCESS_TOKEN)}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Graph HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`);
  return res.json();
}

async function sendText(env, user, text) {
  for (const part of messageParts(text)) {
    await graph(env, { recipient: { id: user }, messaging_type: "RESPONSE", message: { text: part } });
  }
}

async function sendQuickReplies(env, user, text, quickReplies) {
  await graph(env, { recipient: { id: user }, message: { text, quick_replies: quickReplies } });
}

// The clip's bytes from the copy's assets (a fetch of our own hostname would go to UIC).
async function clipBytes(env, audioUrl, origin) {
  const m = audioUrl.match(/\/api\/pronunciation-audio\/h\/([0-9a-f]{40})\.mp3$/);
  if (!m || !env.DB) return null;
  const row = await env.DB.prepare("SELECT json FROM fixed WHERE k = '_audio'").first();
  const asset = row && JSON.parse(row.json).by_hash[m[1]];
  if (!asset) return null;
  const res = await env.ASSETS.fetch(new URL(`/_copy/audio/${asset}`, origin));
  return res.ok ? res : null;
}

async function sendAudio(env, user, audioUrl, origin) {
  // Like the app: upload the clip's bytes first, fall back to the URL attachment.
  try {
    const clip = await clipBytes(env, audioUrl, origin);
    if (clip) {
      const form = new FormData();
      form.append("message", JSON.stringify({ attachment: { type: "audio", payload: { is_reusable: true } } }));
      form.append("filedata", new Blob([await clip.arrayBuffer()], { type: "audio/mpeg" }), "pronunciation.mp3");
      const up = await fetch(`${GRAPH.replace("/me/messages", "/me/message_attachments")}?access_token=${encodeURIComponent(env.PAGE_ACCESS_TOKEN)}`, { method: "POST", body: form });
      const data = await up.json().catch(() => ({}));
      if (up.ok && data.attachment_id) {
        await graph(env, { recipient: { id: user }, messaging_type: "RESPONSE", message: { attachment: { type: "audio", payload: { attachment_id: data.attachment_id } } } });
        return true;
      }
    }
  } catch (err) {
    console.log("audio upload failed", String(err));
  }
  try {
    await graph(env, { recipient: { id: user }, messaging_type: "RESPONSE", message: { attachment: { type: "audio", payload: { url: audioUrl, is_reusable: true } } } });
    return true;
  } catch {
    return false;
  }
}

async function typing(env, user) {
  try {
    await graph(env, { recipient: { id: user }, sender_action: "typing_on" });
  } catch {
    /* typing indicators are best effort, as in the app */
  }
}

export async function foundryChat(env, messages, options) {
  const endpoint = (env.FOUNDRY_ENDPOINT || "").replace(/\/$/, "");
  const deployment = env.FOUNDRY_DEPLOYMENT || "Llama-4-Scout-17B-16E-Instruct";
  let url;
  const payload = { messages, max_tokens: options.num_predict ?? 1000, temperature: options.temperature ?? 0.3 };
  if (options.stop) payload.stop = options.stop;
  if (endpoint.includes("services.ai.azure.com")) {
    url = `${endpoint}/models/chat/completions?api-version=${env.FOUNDRY_INFERENCE_API_VERSION || "2024-05-01-preview"}`;
    payload.model = env.FOUNDRY_MODEL_ID || deployment;
  } else {
    url = `${endpoint}/openai/deployments/${encodeURIComponent(env.FOUNDRY_MODEL_ID || deployment)}/chat/completions?api-version=${env.FOUNDRY_API_VERSION || "2024-10-21"}`;
  }
  payload.stream = true;
  const request = { method: "POST", headers: { "content-type": "application/json", "api-key": env.FOUNDRY_API_KEY }, body: JSON.stringify(payload) };
  const deadline = Date.now() + 25000; // waitUntil work must finish within 30 s
  let failed;
  for (const wait of env.FOUNDRY_TRY_MS || TRY_MS) {
    const left = deadline - Date.now();
    if (left < 500) break;
    try {
      return await oneAnswer(url, request, Math.min(wait, left), left);
    } catch (e) {
      failed = e;
    }
  }
  throw failed;
}

// Azure sometimes takes a question and never starts to answer. One that does come starts within a second, so ask again
// soon instead of waiting (llm_client.py, CHAT_TRY_SECONDS).
const TRY_MS = [3000, 3000, 4000, 6000, 9000];

async function oneAnswer(url, request, startWithin, left) {
  const stop = new AbortController();
  let timer = setTimeout(() => stop.abort(new Error("Foundry didn't start to answer")), startWithin);
  try {
    const res = await fetch(url, { ...request, signal: stop.signal });
    if (!res.ok) throw new Error(`Foundry HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`);
    const decoder = new TextDecoder();
    let text = "";
    for await (const piece of res.body) {
      if (!text) {
        clearTimeout(timer);
        timer = setTimeout(() => stop.abort(new Error("Foundry took too long")), left);
      }
      text += decoder.decode(piece, { stream: true });
    }
    if (!text.startsWith("data:")) return (JSON.parse(text).choices?.[0]?.message?.content || "").trim();
    const choices = text.split("\n").filter((l) => l.startsWith("data:") && !l.includes("[DONE]")).map((l) => JSON.parse(l.slice(5)).choices?.[0] ?? {});
    if (!choices.some((c) => c.finish_reason)) throw new Error("Foundry stopped halfway");
    return choices.map((c) => c.delta?.content || "").join("").trim();
  } finally {
    clearTimeout(timer);
  }
}

export function botEnabled(env) {
  return Boolean(env.PAGE_ACCESS_TOKEN && env.FOUNDRY_API_KEY && env.FOUNDRY_ENDPOINT);
}

// Answer every message in a webhook body. Returns true when all were answered; on any failure
// the caller keeps the body queued so the real bot answers it once UIC is back.
export async function answerWebhook(env, data, origin) {
  const msgs = webhookMessages(data);
  if (!msgs.length) return true;
  const bot = await loadBot(env, origin);
  if (!bot) return false;
  const llm = (messages, options) => foundryChat(env, messages, options);
  for (const msg of msgs) {
    await typing(env, msg.user);
    await handleMessage(env, bot, msg, llm, origin);
  }
  return true;
}

export async function handleMessage(env, bot, msg, llm, origin) {
  const { user, text, source } = msg;
  if (text === "Hello! I'm interested in learning about Woccon." && source === "postback") {
    return sendText(env, user,
      "\ud83d\udc4b Welcome to the Woccon Language Assistant!\n\n" +
      "I'm here to help you learn about the Woccon language and culture. " +
      "Feel free to ask me any questions about Woccon words, grammar, history, or culture!");
  }
  const lower = text.toLowerCase();
  if (["help", "menu", "commands"].includes(lower)) {
    return sendText(env, user,
      "\ud83d\udcda **How I can help you**\n\n" +
      "\u2022 Ask questions about Woccon words and their meanings\n" +
      "\u2022 Learn about Woccon grammar and language structure\n" +
      "\u2022 Discover the history and culture of the Woccon people\n" +
      "\u2022 Get help with pronunciation and language patterns\n\n" +
      "If you'd like interactive practice, you can also ask for a 'vocabulary lesson' or 'grammar lesson'.\n\n" +
      "**Admin commands:** 'reset typing' to re-enable typing indicators");
  }
  if (lower === "reset typing") {
    return sendText(env, user, "\u2139\ufe0f Typing indicators were not disabled for your account.");
  }
  const stateKey = `pron:${user}`;
  if (parseVariantFollowup(text)) {
    const last = await env.QUEUE.get(stateKey, "json");
    if (last) return sendText(env, user, formatVariantsFollowup(last));
  }
  const target = parsePronunciationQuery(text);
  if (target && (await loadPron(env, bot, origin))) {
    const r = resolvePronunciation(bot, target);
    if (r) {
      await env.QUEUE.put(stateKey, JSON.stringify(r), { expirationTtl: STATE_TTL_S });
      const body = formatPronunciationText(r);
      if (r.variants && r.variants.length) {
        await sendQuickReplies(env, user, body, [{ content_type: "text", title: "Other spellings", payload: "PRON_VARIANTS" }]);
      } else {
        await sendText(env, user, body);
      }
      if (r.has_audio) {
        const ok = await sendAudio(env, user, r.audio_url, origin);
        if (!ok) await sendText(env, user, "(I couldn't attach the audio clip; use the pronunciation guide above.)");
      }
      return;
    }
  }
  const histKey = `hist:${user}`;
  const history = (await env.QUEUE.get(histKey, "json")) || [];
  const out = await reply(bot, text, history, llm);
  if (out.lesson) return sendText(env, user, OFFLINE_LESSON_TEXT);
  const next = history.concat(out.history).slice(-HISTORY_MAX);
  await env.QUEUE.put(histKey, JSON.stringify(next), { expirationTtl: STATE_TTL_S });
  const response = out.text;
  if (!response) return sendText(env, user, "I'm sorry, I couldn't process that. Could you try again?");
  const rl = response.toLowerCase();
  // The app offers lesson buttons here; they can't work offline, so the text goes alone.
  if (["yes to begin", "say 'yes'", "say yes"].some((p) => rl.includes(p)) &&
      !["vocabulary lesson", "grammar lesson", "start a lesson"].some((p) => rl.includes(p))) {
    await sendQuickReplies(env, user, response, [
      { content_type: "text", title: "Yes", payload: "YES" },
      { content_type: "text", title: "No", payload: "NO" },
    ]);
  } else {
    await sendText(env, user, response);
  }
  // A word question also gets the word's recording, as in the app: text first, then the clip.
  if (out.word && (await loadPron(env, bot, origin))) {
    const clip = wordQuestionAudio(bot, text, response);
    if (clip) await sendAudio(env, user, clip.audio_url, origin);
  }
}
