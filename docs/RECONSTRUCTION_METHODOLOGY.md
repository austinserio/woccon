# Woccon Reconstruction Methodology

## Family tree (nodes we care about)

```text
PSC  Proto-Siouan-Catawban     ← deep ancestor of both branches
 ├─ Proto-Siouan               ← Crow, Lakota, Tutelo, Biloxi, …
 └─ Proto-Catawban (PC)        ← ancestor of Catawba + Woccon
     ├─ Catawba                ← large (but uneven) documentation
     └─ Woccon                 ← ~143 words (Lawson 1709)
```

- Woccon is **Catawba’s sister**, not its descendant.
- **Proto-Siouan is Proto-Catawban’s sister, not Woccon’s ancestor.** A Proto-Siouan form is outside evidence
  for the shared parent (PSC). Where it differs from Woccon, either side may have changed: Rankin, Carter & Jones
  (1997) treat Siouan *hp, ht, hk* and *m, n* as developed from plain stops and from *w, r* before nasal vowels.
  How to tell which side changed: `how_to_tell_who_changed` in `woccon_language/older_forms.json`.
- Rankin’s commonly cited tree often labels only `Catawban → Catawba*` (Woccon may be omitted as a leaf even when named in prose).
- There is **no finished, published Proto-Catawban lexicon** comparable to the Comparative Siouan Dictionary. Rudes (2000) is the closest applied reconstitution for Woccon.

---

## What Rudes actually did (2000)

Everyday engine = **Lawson ↔ Catawba**, not “derive everything from PSC.”

1. **Philology** — Prefer Lawson 1709 spellings (with Carter); correct copyist/printer errors; treat Lawson as explorer orthography (nasals poorly recorded).
2. **Cognate matching** — Align Woccon forms to Catawba (enriched by Siebert / McDavid notes unavailable to Carter).
3. **Evidence tiers** (his appendices) — certain / partial / possible / PS-only (no Catawba) / loan / unknown.
4. **Reconstitute** phoneme inventory + scrapable morphology from the **certain** set.
5. **Lineage filter** — Internal reconstruction + Esaw/Saraw dialect evidence: which Catawba features are **late innovations** (*b/d*, loss of initial *r*, syncope) and must **not** be projected into Woccon.
6. **PS backup** — When Catawba lacks a cognate but Proto-Siouan has one, treat Woccon as ancestral retention (Appendix 4).

**Proto-Catawban** in this workflow is often **implicit**: shared Catawba+Woccon inheritance minus late Catawba-only changes—not a separately published PC grammar.

**Carter (1980)** stopped earlier: consonant correspondences + cognate-density **classification**. Rudes reused that foundation and pushed into full phonology/morphology reconstitution.

---

## Operational pipeline (how we expand past 143)

**Linear reconstruction pipeline (Option A, Aug 2026):** use scholar spellings at each stage; do not train a phonetic→Lawson exact-match mapper (measured 0/13 on gold phonetics).

```text
Want a Woccon form for gloss G?

1. Attested in English-Woccon / Lawson (cleaned)?
   → use exact community spelling                          (Tier 1)

2. Else: usable Catawba cognate?
   → project via W↔C sound laws to Rudes phonetic form    (Tier 2 reconstruction)
   → emit structured confidence (rules, status, cognate type, disagreement)
   → holdout reports precision *per confidence band* vs Rudes *-reconstructions

3. For NEW teaching display only (Lawson never wrote it):
   → thin Latin display formatter from phonetic             (Tier 2 display)
   → label provenance_status: reconstructed

4. Else PS/PSC cognate + real rule?
   → project cautiously                                     (Tier 2/3)

5. Else
   → do not auto-coin / mark unknown
```

```mermaid
flowchart LR
  G[Gloss] --> A{Attested in English-Woccon?}
  A -->|yes| T1[Tier1 exact community spelling]
  A -->|no| C{Catawba cognate?}
  C -->|yes| P[Sound laws]
  P --> R[Rudes phonetic form]
  R --> Conf[Confidence band]
  Conf --> Gate[Per-band holdout precision]
  R --> D[Display formatter optional]
  D --> T2[Tier2 reconstructed display]
  C -->|no| U[Unknown]
```

| Stage | Spelling used | Source |
|-------|---------------|--------|
| Tier 1 (known words) | Exact English-Woccon `woccon` field | Community list / cleaned Lawson |
| Reconstruction check | Exact Rudes `*`-reconstitutions | Rudes 2000 appendix |
| Comparative input | Exact Catawba forms (with diacritics) | Speck / Lieber / Gatschet / Rudes / Carter |
| Tier 2 display | Latin surface from phonetic | [`lawson_speller.py`](../woccon_reconstruction/lawson_speller.py) — **not** recovered Lawson |

**What we explicitly do not do:** turn `kus` into `cose` via learned grapheme rules and call that reconstruction accuracy. Lawson explorer orthography is underdetermined from phonetics at n≈34 train pairs.

Legacy expansion diagram (scholarly context):

```mermaid
flowchart TB
  A[Lawson philology] --> B[Cognate match W ↔ Catawba]
  B --> C[Tier evidence]
  C --> D[Lock correspondences from certain set]
  D --> E[Lineage filter: PC retention vs Catawba innovation]
  E --> F{Gloss needed?}
  F -->|attested| T1b[Tier 1 lexicon]
  F -->|Catawba cognate| T2b[Project Woccon candidate]
  F -->|PS/PSC only| T23[Selective PS/PSC projection]
  F -->|no evidence| X[No coin / speculative only]
  T2b --> G[Validate with Woccon rule base]
  T23 --> G
  G --> H[Committee gate + provenance]
  H --> I[Teaching surface: Tier 1 default]
```

### Where each ancestor fits

| Job | Best input | Notes |
|-----|------------|--------|
| Normalize / teach the 143 | Lawson + Catawba | Rudes/Carter core |
| Coin new words when Catawba has the gloss | **Catawba → Woccon** via W↔C correspondences | **Main expansion path** |
| Block copying Catawba innovations | PC / Catawba-internal evidence | Filter, not generator |
| Gaps with no Catawba cognate; deep prefixes | **PS / PSC** | Backup + morphology (e.g. instrumentals like *ru-*) |
| Full Siouan–Yuchi deep genetics | Out of scope for lexicon expansion | Kasak-style work; not a prerequisite |

**PSC is step 3, not the default crank.** Starting every coinage from PSC without Woccon-specific diachronic rules yields **Catawba-shaped** output (same trap entered through a different door).

---

## Three kinds of “rules” (do not conflate)

In rewrite notation `A → B`, **A** is the **LHS** (left-hand side / input), **B** the RHS (output).

| Kind | LHS looks like | Safe use |
|------|----------------|----------|
| **Orthographic / reconstitution** | Lawson graphemes (`⟨auh⟩`, elongated s, copyist fixes) | Lawson spelling → phonemic Woccon only |
| **Sister correspondences** | Woccon ↔ Catawba segments (e.g. W *r* ↔ C *n/y/d*) | Catawba → putative Woccon (and reverse checks) |
| **True diachrony** | Proto phonemes (`PSC *mn`, `*wi-`) | PSC/PS → Woccon **only where attested with coverage** |

Current `rules_unified.json` and extracted grammar notes are a **mix** of all three. Before any auto-coiner ships, rules must be **split and tagged** by kind, with coverage/status (`established` / `tentative` / `singleton`).

**Holdout test (required before trusting projection):** train correspondences on ~113 Lawson items with known cognates; score on ~30 held-out attested forms. Report **precision and coverage per confidence band**, plus per-rule diagnostics (rule vs coincidence). Legacy blended accuracy remains a diagnostic only.

---

## Data shapes (roadmap R0 / R1)

Plain-language: two first-class tables (panel DB or versioned JSON), linked to existing `canonical_lexicon` / `canonical_rules`.

### Cognate set (one meaning / etymon)

| Field | Purpose |
|-------|---------|
| `id` | Stable ID |
| `gloss` | English meaning |
| `lawson_form` | Attested spelling (nullable if gap-fill) |
| `woccon_reconstituted` | Rudes-style phonemic form (nullable) |
| `catawba_form` | Comparator (nullable) |
| `catawba_dialect` | `esaw` / `saraw` / `unknown` / null |
| `proto_siouan` / `psc_form` | Optional deep form |
| `evidence_tier` | `certain` \| `partial` \| `possible` \| `ps_only` \| `loan` \| `unknown` |
| `citation_*` / `source_excerpt` | Provenance |
| `notes` | Innovations, copyist fixes, caveats |

### Correspondence (reusable sound/morph rule)

| Field | Purpose |
|-------|---------|
| `id` | Stable ID |
| `rule_kind` | `orthographic` \| `sister_wc` \| `diachronic_psc` \| `diachronic_ps` |
| `lhs` / `rhs` | Input → output segments or graphemes |
| `environment` | e.g. word-initial; before oral V |
| `direction` | `w_to_c` \| `c_to_w` \| `psc_to_w` \| … |
| `status` | `established` \| `tentative` \| `singleton` |
| `example_cognate_ids` | Links into cognate sets |
| `source` | Rudes/Carter/… citation |

Projection engine (roadmap R3) reads **only** `sister_wc` / diachronic rows with `established`/`tentative` status; orthographic rows never apply to PSC input.

---

## Teaching / publication tiers

| Tier | Meaning | Default learner use |
|------|---------|---------------------|
| **1** | Attested Woccon (Lawson + confirmed community) | Default drills |
| **2** | Strong Catawba (+ correspondence) projection; optional PS backing | Intermediate / labeled — **gated by confidence band** |
| **3** | Speculative / typology-only / low coverage | Reference only |

**Confidence bands** (orthogonal to provenance tier; see RECONSTRUCTION_AGENT_HANDOFF.md §1): high / medium / low from rule status, cognate type, and input ambiguity. Committee policy is tier-×-band specific (e.g. high-confidence Tier 2 may enter classrooms with disclaimer once precision @ high clears ~85–90%; medium/low stay reference-only).

Map to `grammar_tier` + `pattern_origin` as in [RECONSTRUCTION_ROADMAP.md](RECONSTRUCTION_ROADMAP.md); candidates also carry `confidence_band`.

---
