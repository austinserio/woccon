# Pronunciation audio (Kokoro batch TTS)

Pre-generated MP3 clips for **English-Woccon community pronunciation guides**. The control panel **Listen** button plays Kokoro audio when a clip exists; otherwise it falls back to browser `speechSynthesis`.

**Status (Aug 2026):** R6-b implemented — ~250 clips from staging/DB guides, served at `/api/pronunciation-audio/{filename}`.

---

## Architecture

```mermaid
flowchart LR
  EW[English-Woccon doc / staging JSON]
  DB[(canonical_lexicon.pronunciation)]
  GEN[generate_pronunciation_audio.py]
  KOK[Kokoro-82M CPU + misaki G2P]
  MP3[data/pronunciation_audio/*.mp3]
  MAN[manifest.json]
  API[GET /api/pronunciation-audio/]
  UI[PronunciationGuide.tsx Listen]

  EW --> DB
  DB --> GEN
  GEN --> KOK --> MP3
  GEN --> MAN
  MAN --> API
  DB --> API
  API --> UI
```

| Layer | Role |
|-------|------|
| **Ingest** | `English-Woccon.json` / base-vocab sync merges `pronunciation` onto **base** lexicon rows |
| **Phonemes** | `panel_api/services/kokoro_phonemes.py` — syllable G2P + **CAPS = stress** (avoids spelling acronyms) |
| **Filter** | `is_speakable_pronunciation()` — skips citations, grammar notes, English glosses |
| **Batch** | `scripts/generate_pronunciation_audio.py` — Kokoro synth, human-readable filenames, manifest |
| **Serve** | `panel_api/routes/pronunciation_audio.py` — static MP3 + JWT not required |
| **Panel** | `pronunciation_audio_url` on lexicon API; `PronunciationGuide` plays MP3 or browser fallback |

---

## Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `PRONUNCIATION_AUDIO_DIR` | `data/pronunciation_audio` | MP3 output + `manifest.json` |
| `KOKORO_VOICE` | `af_heart` | Kokoro voice id |
| `KOKORO_SPEED` | `0.8` | Speech rate |
| `KOKORO_LANG_CODE` | `a` | Kokoro pipeline lang (`a` = American English) |
| `HF_HOME` | — | Hugging Face cache (set to `data/hf_cache` to keep models in-repo dir) |
| `WOCCON_PRONUNCIATION_DRIVE_ID` | — | Google Doc id for English-Woccon (ingest / base-vocab merge) |
| `PORT` / `WOCCON_BACKEND_PORT` | `8000` / same | Backend port; Vite proxy target |

See `.env.example` for copy-paste blocks.

---

## Output layout

**Filenames** (human-readable, not content hashes):

```text
roosome - Acorns (rue-sa-may).mp3
tau-unta-winnik - Axe (ta-oo-oon-ta-we-neek).mp3
week - Shot (way-ayk).mp3
```

**Manifest** (`data/pronunciation_audio/manifest.json`):

- Keyed by SHA1 of normalized guide text
- Stores `filename`, `kokoro_text`, `woccon_ids`, `lexicon_rows`, voice/speed

**API lookup:** `pronunciation_audio_url(guide)` → `/api/pronunciation-audio/{url-encoded-filename}` only if:

1. Guide passes `is_speakable_pronunciation()`
2. Manifest entry exists
3. MP3 file is on disk

---

## Guides follow Rebecca Fecher's sound key

`woccon_language/sound_guides.json` lists each older guide beside its spelling under the key of Dec 30, 2026 (c = tch, j = y,
au = aw). `normalize_pronunciation()` applies it everywhere, so re-reading the older English-Woccon sheet doesn't bring the old
sounds back, and a clip made for an old guide no longer plays. The 79 clips for the changed guides were made on Dec 30, 2026. Clips for the
old guides are still in the folder, but nothing plays them.

The words Rebecca sent on Dec 30, 2026 came without guides. The `guide` beside each in `woccon_language/community_additions.json` was put together from the
community's guides for its pieces and the key above, and is waiting for Rebecca to check; change it there, make a new clip, and run
`scripts/apply_community_additions.py` (it never replaces a guide already in the dictionary, so clear the old one first).

---

## CAPS = stress (critical)

Community guides use **CAPS for stressed syllables** (English-Woccon convention).

Kokoro/misaki treats ALL-CAPS tokens as **letter-by-letter acronyms** (`CHOO` → C-H-O-O). Fix in `kokoro_phonemes.py`:

1. Split guide on hyphens/spaces into syllable chunks
2. Lowercase each chunk for misaki G2P
3. Insert IPA primary stress `ˈ` before the vowel in CAPS chunks
4. Send Kokoro markdown override: `[RUE-chay-ha](/ɹˈu ʧA hɑ/)`

**Do not** remove this pipeline without re-testing `RUE-chay-ha`, `CHOO`, `WAWN`, etc.

---

## Speakability filter

`is_speakable_pronunciation()` in `panel_api/services/pronunciation_audio.py` decides what gets batch-generated and what gets a `pronunciation_audio_url`.

| Rejected | Example | Why |
|----------|---------|-----|
| Grammar / meta | `mo= good and ne= questioning mode marker` | Not a syllable guide |
| Citations | `[Carter, 173]`, `[Rudes(2000), 240]` | Bibliography, not phonetics |
| English glosses | `little man`, `wind blowing angry` | Meaning explanation from source line |
| Empty / no letters | — | Nothing to speak |

| **Allowed** | Example | Notes |
|-------------|---------|-------|
| Hyphenated guides | `rue-sa-may`, `ta-oo oon-ta we-neek` | Normal case |
| Space-separated respellings | `way ayk` | Allowed when not all common English words |
| Single syllable | `hay`, `wee` | Short clips; may sound brief |

To block a new gloss pattern, add words to `_COMMON_GLOSS_WORDS` (all words in phrase must match to reject).

---

## Panel behavior

- **Base entry** rows carry pronunciation from vocab sync; **variant** rows often have `pronunciation: null` — Listen on the **base** card (`is_base_entry=true`).
- `GET /api/lexicon/base`, `/api/lexicon`, grouped views attach `pronunciation_audio_url` via `panel_api/services/serializers.py`.
- `PronunciationGuide.tsx`: MP3 if URL present; on play error → browser TTS fallback.
- Attestation expander shows alternate spelling pronunciation only when that variant row has its own guide.

---

## Key files

| Path | Purpose |
|------|---------|
| `scripts/generate_pronunciation_audio.py` | Batch generator CLI |
| `panel_api/services/kokoro_phonemes.py` | CAPS stress + misaki G2P → Kokoro IPA |
| `panel_api/services/pronunciation_audio.py` | Hash, manifest, speakability, URLs, filenames |
| `panel_api/routes/pronunciation_audio.py` | `GET /api/pronunciation-audio/{filename}` |
| `panel_api/services/serializers.py` | Adds `pronunciation_audio_url` to lexicon responses |
| `panel/src/components/PronunciationGuide.tsx` | Listen UI |
| `requirements-tts.txt` | Kokoro/misaki deps (Python 3.10–3.12) |
| `scripts/test_pronunciation_audio.py` | Speakability, filenames, hashes |
| `scripts/test_kokoro_phonemes.py` | Syllable split + markdown override |

---

## Tests

```bash
python3 scripts/test_pronunciation_audio.py
.venv-tts/bin/python scripts/test_kokoro_phonemes.py
```

Run speakability tests after any filter change.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Listen uses browser voice | No MP3 / URL null | Check base row has `pronunciation`; run generator; verify speakability |
| Login / panel broken | Backend down or wrong port | `PORT=8003 ./run-panel-dev.sh`; port 8000 often not Woccon |
| `way ayk` had no clip | Was blocked as multi-word gloss | Fixed — respellings with non-English tokens allowed |
| `[Carter, 173]` spoke "Carter" | Bad ingest pronunciation | Filter rejects; fix upstream staging row |
| `(little man)` on he-to | English gloss in parens | Filter rejects; needs real phonetic guide in doc |
| Clip sounds wrong | G2P limit | Prefer **light, per-guide** tweaks; see cautions below |
| New routes 404 | Stale backend | Restart `./run-panel-dev.sh` |

**Verify API:**

```bash
curl -sf http://127.0.0.1:8003/health
# After login, lexicon row should include pronunciation_audio_url when clip exists
```

---

## Related docs

- [CONTROL_PANEL.md](CONTROL_PANEL.md) — panel dev, dictionary, base vocab + pronunciation merge
- [RECONSTRUCTION_ROADMAP.md](RECONSTRUCTION_ROADMAP.md) — R6-b pronunciation layer
- RECONSTRUCTION_AGENT_HANDOFF.md — multi-lane coordinator handoff
- CLAUDE.md — repo commands index
