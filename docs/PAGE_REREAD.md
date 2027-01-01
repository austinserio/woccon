# Verified page re-reading

How to get word forms out of a scanned source **with every phonetic mark intact**, and prove it.
Built Dec 2026 after audits showed the earlier pipeline had corrupted most stored forms.
Verified readings from this workflow are also meant to train a local reader; see
LOCAL_READER_PLAN.md.

## Why this exists

| What we found (Dec 19–20, 2026) | Evidence |
|---|---|
| The Rudes 2000 cognate seed was built from Google Drive's PDF→Doc OCR: 46 of 153 printed forms right. | Page-image audit, `woccon_language/cognate_sets/rudes2000_page_audit.json` |
| Local vision models read letters but not nasal hooks: Qwen3.6-27B kept 6/37, Gemma 4 31B 18/35, at best. Prompting moved Qwen from 3 to 6. | Benchmark in `data/review/qwen_ocr_test_2026-12-19/` |
| The second step (a model retyping words from OCR text into JSON) added its own errors: ə→æ, ǫ→q, n→m, words from the neighbouring column, glosses of the neighbouring word. | Catawba spot-check, `data/review/catawba_spotcheck_2026-12-19/` |
| Only ~37% of the 3,890 Catawba entries were exactly right; ~24% had a wrong letter. | same |
| A clean-context Claude Opus reader on zoomed strips matched a careful page reading on 150/153 Rudes forms and 38/38 nasal hooks; on Speck 1934 it matched 20/20 page-checked entries, and two blind readers agreed on 93% of marked words. | `data/page_reread/speck1934_2026-12-20/calibration.json` |

What made the difference, in order: **model** (Opus vs local models), **framing** (zoomed strips,
not whole pages), **copy-don't-retype** (forms are taken verbatim from the reading), **independence**
(clean-context readers that never see answers), and **a calibration gate** before trusting a source.
Prompt wording mattered least; it is still pinned per source so readers use the same characters.

## The workflow

Code: [`page_reread/`](../page_reread). CLI: [`scripts/page_reread.py`](../scripts/page_reread.py).
Reader agent: .claude/agents/page-reader.md. Tests:
`python scripts/test_page_reread.py`.

1. **Notation sheet** — `page_reread/sheets/<id>.json`: which character to write for each printed
   mark, look-alike code points to fold (ǝ→ə, ·'→'·), known legacy extraction errors (used only to
   *find* corrupted stored words), and calibration thresholds. Copy `default.json` for a new source;
   look at one page first and list every mark it prints. Check the book's own key before folding any
   letter: Speck 1934 prints both a (as in *father*) and ɑ (alpha, as in *sun*), and a fold of ɑ→a hid the
   second one from every reader until Dec 31, 2026. `python scripts/page_reread.py prompt --sheet <id>`
   shows the reader prompt the sheet produces.
2. **Prepare** — cut pages into strips, one isolated folder per reader, plus a double-read folder:
   ```bash
   python scripts/page_reread.py prepare --pdf "<source>.pdf" --sheet <id> \
       --run data/page_reread/<id>_<date> --double-read 10-13,55-58
   ```
   Defaults: 6 strips per page, 300 dpi, 12 pages per reader. Two-page spreads (e.g. Rudes) need the
   page split into columns first (`page_reread.strips.page_strips(x_range=…)`); the CLI cuts full width.
3. **Read** — in Claude Code, run one **page-reader** agent (model opus, fresh context) per reader
   folder, giving it that folder's `TASK.txt`. Run them in parallel; check with
   `python scripts/page_reread.py status --run …`. This uses the Claude plan, not the API. Readers
   must not see the staging file, the panel, or any answer key.
4. **Calibrate** — build an answer key: ≥15 forms a person (or a prior page-image check) read off the
   page, as `[{"page": <pdf page>, "printed": "<form>"}]`. Then:
   ```bash
   python scripts/page_reread.py grade --run … --sheet <id> --key key.json
   ```
   Passes when the key is ≥95% exact (raised marks compared as one class) and the double read agrees
   on ≥90% of marked words. Read the misses: Speck's two "misses" were a look-alike code point (ǝ vs ə),
   which became a fold in the sheet.
5. **Match** — `python scripts/page_reread.py match --run … --sheet <id> --staging <staging.json>`
   writes `<run>/matches.json` and changes nothing. Statuses: `unchanged`, `apostrophe_style`,
   `marks_differ`, `letters_differ` (legacy error undone) — confident; `+variants` (same letters with
   different marks on the page), `fuzzy`, `not_found` — need a person.
6. **Apply** — `python scripts/page_reread.py apply --run … --staging … --method opus_page_reread_<date>`.
   Refuses unless calibration passed. Backs up the staging file to `data/backups/`, replaces confident
   forms (keeping `catawba_prev` and a `verification` record on each entry), and updates the panel's
   Catawba rows: confident ones keep their status; variants, fuzzy and not-found go to **pending** with
   a reviewer note. Back up `data/woccon.db` first. Rows are resolved before any is changed, so
   entries that swap spellings cannot capture each other's rows.

## Hard scans (low resolution, broken marks)

Check the scan before cutting strips: `doc[i].get_images()` gives its size and bit depth. At about
200 dpi in black and white, expect broken hooks and do this instead of the default cut:

1. Cut strips with `page_reread.broken_marks.native_strips()` (own pixels, doubled, 8 per page). The
   default cut re-renders the page and blurs the specks that matter. Keep the full line in view.
2. Say in the sheet's `layout_note` how a mark breaks and where the leftover speck sits.
3. Ask for `[?]` after a vowel when unsure. Never ask for a best guess.
4. Read twice, blind. Then `settle(read_a, read_b)` looks up each doubtful vowel in clear printings of the
   same word elsewhere. `hook`/`plain` are proposals; `conflict` and `none` go to a person.
5. Evidence from word structure (Rudes builds "comb" on "hat") or from another author is worth a note
   beside the word. It is not a reading of the page.

On Rudes 2000 this settled 18 of 30 doubtful vowels, and the same-word check had an answer for 12 of the
13 left. Measurements and what they mean for training: LOCAL_READER_PLAN.md.

## Reading for rules, not only for words

A correct transcription does not find the sound changes. The first pass over Rudes and Carter missed
several because nobody had asked about them. The questions below, put by a project reviewer, are what found them.
Ask all of them of every source (they are in `page_reread/rule_finder_prompt.txt`):

| Ask | What it found |
|---|---|
| Does the author give older (proto) forms, and at which stage? | older-form evidence for 24 words, `woccon_language/older_forms.json` |
| Which side of the family is that older form from? | Proto-Siouan is a sister of Proto-Catawban, not Woccon's parent; several of our notes had it wrong |
| What changes can be known from the evidence, in both directions, Catawba to Woccon and Woccon to Catawba? | Rudes's own rules fit where machine-learned ones failed |
| Is there a sound change tucked inside a single word entry or a bracket? | r to n beside a nasal vowel, in "four" |
| Does the author call a spelling a mistake? | *Tauh-he* for *Taus-se*, so not a real h : s match |
| What is each part of the word, and where is that part defined? | *hauk* "plus"; the source of "man path"; "sea" and "grass" as separate words |
| Is there more to draw from a word already covered? | the ending shared by snow and rain; "wife" beside "old woman" |
| Is a small printed mark a real diacritic, or a bracket or dirt? | a bracket taken for a mark |
| Are other marks being missed the same way? | long accented vowels and glottal stops in Speck |
| Were the rules built on the old, poor OCR? Check them again. | the 26-question rule check, Dec 28 |
| Now the text is right, has anyone read it again closely? | the Dec 29 closer read |

Before saying which language changed, compare all three: Proto-Siouan, Catawba, Woccon. If two agree, the third
probably changed. If Woccon and Catawba agree against Proto-Siouan, or there is no Catawba match, these
forms cannot say. New leads for sources: SOURCE_LEADS.md.

## Reviewing against the page image

Every re-read entry records where it was read: `source_image` on the staging entry and the panel
row (page, strip, line, and the strip's position as fractions of the page), plus `catawba_prev`
(the old OCR form) and `verification_status`. In the panel's **Dictionary → To review → Catawba** list each card shows:

- the printed strip, cut from the source PDF on demand (`GET /api/pending/catawba/{id}/source-image?context=0–3`;
  3 = whole page; cached in `data/strip_cache/`). If the PDF is not on the server it is fetched once
  from Drive by the document's `drive_file_id` (needs Drive credentials);
- the word itself, boxed. `source_image.word` is the box around the printed word (`[x0, y0, x1, y1]` as fractions
  of the page) and `word_rest` holds any pieces carried onto the next line. The picture opens zoomed in on it, like
  the review sheets. Every staged Catawba entry has one (Dec 30, 2026). For new entries run
  `python scripts/locate_entries.py --out places.json`, look at the doubtful ones by eye, then
  `python scripts/apply_word_boxes.py --places places.json --write`. The boxes must be in the staging JSON as well as
  the database, because opening the library copies them from there;
- the page reading next to the old OCR form, and the reviewer note;
- one-click choices when the page prints the word with different marks (`variant_review`) or has a
  close but different word (`needs_review_close_match`), and a box to type the form as printed.

Saving a form also updates the staging entry (`verification.status = reviewed`, old form kept), so the
next staging sync does not delete the edit or re-add the old form as a duplicate. Entries without a
page number (`needs_review_not_found` with no page) have no image; 23 Speck entries are in that state.

Check the gloss as well as the form: a close match can point at the right letters in the wrong place
(Speck "naci·a'tcere 'I am frightened'" was matched to p.30 "naci·ani'tcere 'I am afraid made'";
the printed strip shows the gloss mismatch at once).

## Asking a person to check readings

Use a side-by-side review page (`page_reread/review_page.py`): the printed word on top, the possible
spellings below as buttons with the difference highlighted, and an optional quick skim of words the
readers agree on. Steps:

1. `find_word()` locates each word from the reader's line; words it isn't sure of need a box by hand.
2. Write the spec (format in the module docstring): a few plain questions about shapes, not marks' names.
3. `contact_sheet()`, and look at every crop. Then `build()`.
4. Publish `index.html` and `images.js` as a private artifact and declare the `db` capability.
5. Read the `answers` collection back with `read_answers()`.

Then fill `key_template.json` and write `corrections.json` in the run folder, and run
`python scripts/apply_reading_corrections.py <run>`. It keeps the readers' own text in `out_raw/` (grade
readers on that) and writes the corrected text to `out/` (use that for training and matching). When an
answer shows a pattern, check every other place the same mark occurs on the print before correcting it.

First used Dec 28, 2026 on 92 words from Gatschet, Matthews, Siebert and Lieber. Of 70 words both
readers agreed on, 4 were still wrong, so agreement between readers is not proof.

## Extraction copy-check

`drive_extract.extract_from_chunk` now marks every Catawba entry with `verbatim_in_source` (is the
form, character for character, in the text the model was given?) and counts `catawba_not_verbatim`
in the file audit. The Catawba prompt says forms must be copied and glosses must be the word's own.
This catches retyping; it cannot catch marks the OCR itself dropped — that is what re-reading is for.

## Status by source (updated Dec 29, 2026)

| Source | Entries | Re-read | Notes |
|---|---|---|---|
| Rudes 2000 appendices (cognate seed) | 81 sets | by hand + blind Opus check | applied; 12 faint/disputed readings in `data/review/rudes2000_unsure/` |
| Rudes 2000 (whole paper), Carter 1980, Rudes 1985 | prose and tables | yes, twice, blind (Dec 29) | for rules and older forms; Carter and Rudes 1985 readings agree on every word form; Rudes 2000 is a hard scan, see above. The seed corrections were reviewed and applied the same day. |
| Speck 1934 | 1,557 | yes, **calibration superseded (Dec 23)** | applied: 835 verified, 722 pending review. Speck's own symbol key (pp. xvi-xviii) shows two systematic reader errors: `''` is stress + glottal stop (`'ʾ`, 195 staged entries, 146 "verified"), and the tick-over-dot "!" is a long accented vowel (`'·`, mostly read as a plain tick). The sheet is fixed; corrections not yet applied. See docs/LOCAL_READER_PLAN.md. |
| Siebert's handwritten notes, items 507922, 734367, 734374, 734375 | 1,568 forms, 269 remarks | yes, twice, blind (Dec 29) | 126 pages. `python -m page_reread.compare_notes <run>` compares two readings page by page; a third pass settled 56 forms on the image and left 42 marked unsure. The readings stay in `data/` (not in the repository). `woccon_reconstruction.evidence` searches them. |
| Shea 1984, *A Catawba Lexicon* (English-Catawba section, pp. 44-258) | 915 | yes, once (Dec 30) | Trial: 35 of 35 key words right, two readers agreed on 311 of 313. Staged by `scripts/build_shea_staging.py`: Swadesh, Michelson and Speck's notebooks only, since the rest repeat sources we hold in the original. 86 have a mark the reader was unsure of and are marked for checking. Every entry has its word boxed on the page (`scripts/box_shea_words.py`, run after the staging script); all boxes were looked at |
| Gatschet 1900, Lieber 1858, Matthews 1967, Gallatin 1836, Siebert 1945, Grimm 1987, Mills 1826, Aubin 2004 | 2,333 | not yet | spot-check error patterns in `data/review/catawba_spotcheck_2026-12-19/`; Dutta & Kaufman 2020 has a text layer — use it instead of re-reading |

Not yet done anywhere: checking English glosses against the gloss lines in the readings.
