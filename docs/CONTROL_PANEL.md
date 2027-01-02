# Woccon Control Panel

Monorepo admin UI for reviewing extracted lexicon and grammar rules, uploading scholarship (PDF, txt, docx, Google Drive links), and approving words and rules, which puts them straight into the dictionary, the rules and the bot.

## Quick start (local)

**Panel only** (backend + Vite dev server):

```bash
cp .env.example .env        # set JWT_SECRET, PANEL_ADMIN_PASSWORD, etc.
alembic upgrade head        # optional; startup also runs create_all + bootstrap
./run-panel-dev.sh          # starts backend + Vite; Ctrl+C stops both
# If port 8000 is busy: PORT=8003 ./run-panel-dev.sh
# Open http://localhost:5173/panel/login
```

**Panel + Messenger** (tunnel + backend + Vite — one command):

```bash
./run-local-full.sh
# Panel UI: http://localhost:5173/panel/login
# Webhook:  https://<CLOUDFLARE_TUNNEL_HOSTNAME>/webhook
# Stop stale processes: ./run-local-full.sh --stop
```

See [LOCAL_DEV.md](../LOCAL_DEV.md) for Cloudflare tunnel setup.

Or run backend and frontend in **separate terminals** (stopping one does not stop the other):

```bash
# Terminal 1 — backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
WOCCON_MODE=server python app.py

# Terminal 2 — frontend
cd panel && npm install && npm run dev
```

To stop stale dev processes left on ports 5173/8000: `./run-panel-dev.sh --stop` (panel only) or `./run-local-full.sh --stop` (full stack including tunnel).

Default admin (from `.env`): `PANEL_ADMIN_EMAIL` / `PANEL_ADMIN_PASSWORD`.

Production build:

```bash
cd panel && npm run build
# Serves at http://localhost:8000/panel/ when panel/dist exists
```

## Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `DATABASE_URL` | `sqlite:///./data/woccon.db` | Local dev SQLite; app connection |
| `POSTGRES_DATABASE_URL` | — | Azure Postgres URL for prod sync/migrate/pull (see below) |
| `JWT_SECRET` | (required in prod) | JWT signing |
| `JWT_EXPIRE_MINUTES` | `1440` | Token lifetime |
| `PANEL_ADMIN_EMAIL` | `admin@woccon.local` | Bootstrap admin |
| `PANEL_ADMIN_PASSWORD` | `changeme` | Bootstrap password |
| `PANEL_CORS_ORIGINS` | `http://localhost:5173,...` | Vite dev CORS |
| `WOCCON_UPLOAD_DIR` | `data/uploads` | Stored uploads |
| `DUPLICATE_THRESHOLD` | `0.85` | Pending duplicate flag |
| `WOCCON_DICTIONARY_PATH` | unified JSON path | JSON backup path |
| `WOCCON_RULES_PATH` | unified rules path | JSON backup path |
| `PDF_OCR_ENABLED` | `true` | Auto vision OCR for scanned PDF pages |
| `PDF_OCR_MIN_CHARS_PER_PAGE` | `50` | Trigger OCR when pdfplumber yields fewer chars |
| `PDF_OCR_DPI` | `200` | Render resolution for vision OCR |
| `PDF_OCR_MODEL` | (uses `ANTHROPIC_MODEL`) | Claude model for page transcription |
| `PANEL_PUBLIC_BASE_URL` | `http://localhost:5173` | Base URL for invite/reset email links |
| `EMAIL_MODE` | `log` | `log` = print links to server log; `smtp` = send mail |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | — | SMTP relay (SendGrid, M365, etc.) |
| `SMTP_USE_TLS` | `true` | STARTTLS on SMTP |
| `INVITE_EXPIRE_HOURS` | `168` | Invitation link lifetime |
| `PASSWORD_RESET_EXPIRE_HOURS` | `24` | Password reset link lifetime |
| `GA_MEASUREMENT_ID` | (blank = off) | Google Analytics 4 ID, `G-…` (see below) |

Scanned PDF OCR requires `ANTHROPIC_API_KEY` (Anthropic-only for vision). Library shows **Vision OCR** / **Hybrid OCR** on documents when OCR was used.

Machine admin endpoints (`/admin/reload-language`, `/admin/ingest-drive`) still use `INGEST_DRIVE_SECRET`.

### Messenger / assistant data source

With default `WOCCON_LANGUAGE_SOURCE=panel_db`, the Woccon assistant (Messenger and `POST /message`) loads lexicon and community rules **from the same SQLite/Postgres DB** as the control panel (`DATABASE_URL`), not from `dictionary_unified.json` / `rules_unified.json`. Those unified files are backup exports (`panel_api/services/language_export.py`); treat old unified JSON as archival.

The bot reads the words and rules again a moment after any change to them in the panel: an approval, an edit, a delete or a new order (`panel_api/services/bot_refresh.py`). After a script changes the database from outside the app, call `POST /admin/reload-language`. Set `WOCCON_LANGUAGE_SOURCE=json` only if you intentionally want file-based loading.

### Google Analytics

Set `GA_MEASUREMENT_ID` in the server's `.env` and recreate the app container
(`docker compose up -d app`); no rebuild is needed. Leave it blank in local dev so your own visits
aren't counted. Messenger chats are not counted, only panel pages.

In Google Analytics, open the web data stream, then Enhanced measurement, then the advanced
settings under Page views, and turn **off** "Page changes based on browser history events". The
panel reports each page itself, so leaving it on counts pages twice.

Every page is reported by path. On the public pages (rules, dictionary, comparative) these are also
sent, with what was clicked in the built-in **Content type** and **Content ID** dimensions:

| Event | Sent when a visitor |
|-------|---------------------|
| `open_entry` | opens a dictionary word or cognate set |
| `play_audio` | presses Listen |
| `view_source`, `open_document` | opens a citation, or the document behind it |
| `view_printed_word` | opens the printed Catawba word |
| `change_view`, `apply_filter` | switches a tab or grammar area, or picks a filter |
| `search`, `search_no_results` | searches (the words are in **Search term**) |

Google's tag adds scrolling, outside links, form use, rough location and device. Clicks on
signed-in pages are not sent, so unpublished material stays out. Query strings are dropped, no name,
email or role is sent, searches with a digit or `@` are skipped, ad features are off, and the invite
and password reset pages are never reported because their links carry one-time tokens.

The code is `panel/src/analytics.ts`. If you change what is collected, change the Privacy page
(`panel/src/pages/Privacy.tsx`) to match.

## What visitors see without signing in

Approved words and rules, with their citations and the short passages quoted from each source. Words still waiting for
review, page pictures and source documents need a sign-in.

Siebert's card file is a Catawba source that only signed-in people see, whatever their role. Its words sit in the Catawba and
Saraw lists beside the others, with their card number and a link to the card at the American Philosophical Society. In the
database they have the status `signed_in` in place of `approved`, so the public lists, the review queues and the bot leave
them out. After new card readings, run `python scripts/load_siebert_cards.py --write` where the database is
(`panel_api/services/siebert_cards.py`). Words told by Sally Brown alone are filed as "Likely Saraw", as in Speck.

Search works with or without the special marks: `namaya` finds *namá·yaʔ* (`panel_api/services/plain_search.py`). Whole words come
first, then matches as typed, then words that match once the marks are ignored. Typing the marks gives the exact matches only, if there are any.

### Chat

`/panel/chat` is the Messenger bot on the web, open to anyone. `POST /api/chat` runs the same `process_message` as Messenger, with
`web_chat.WebChannel` collecting the answer in place of Facebook, so words, lessons, buttons and recordings stay the same in both.

- **Limits:** 20 messages a minute and 200 an hour from one address, 1,000 characters each, and 1,500 a day for the whole site
  (`WEB_CHAT_DAILY_LIMIT`). It has its own queue (`WEB_CHAT_WORKERS`, default 3), so a rush on the web can't hold up Messenger.
- **Privacy:** what people type is not saved, and not logged unless an error happens to quote part of an answer. The server forgets
  a conversation after an hour without a message. The Privacy page says so; keep the two in step.
- **"Ask about this"** on a dictionary word, a rule or a Comparative card (`AskAbout.tsx`) opens the same chat in a window over the page.
  The request adds `about: { kind, id }`, never the entry's text: `entry_chat.py` reads the approved record itself and gives the AI that
  entry and a few related ones, each form labelled with its language. Quoted source passages are left out, because many come from scans
  that lost their marks. A reply with a marked or starred form that is in none of those records is replaced by the entry itself. Same
  limits and queue as the chat. Test: `python scripts/test_entry_chat.py`.
- **Test:** `python scripts/test_web_chat.py`, with a stand-in for the AI. Add `--serve 8017` to open the page on this machine.

## Team access and roles

| Role slug | Label | Access |
|-----------|-------|--------|
| `admin` | Admin | Full access, audit, team management, re-extract |
| `worker` | Community language worker | To review lists, Reconstruction, upload, edit dictionary/rules |
| `linguist` | Linguist | Reconstruction page: answers and comments only; otherwise the same as member |
| `member` | Community member | Read-only: dictionary, grammar rules, comparative data, library and the Reconstruction page |

Bootstrap admin is created from `PANEL_ADMIN_EMAIL` / `PANEL_ADMIN_PASSWORD` on first startup. Additional users are **invited** by an admin (Team page); they complete signup with first name, last name, and password.

### Where things are reviewed

There is no separate Pending page (`/panel/pending` goes to Grammar rules). Each page has **Browse** and **To review**; the menu shows how many are waiting.

The menu always opens a page on Browse, in Woccon. To review lists both languages under their own headings, with an All, Woccon and Catawba filter. How the panel looks, and the phone rules: [PANEL_DESIGN.md](PANEL_DESIGN.md).

| Page | To review |
|---|---|
| Grammar rules | Woccon rules; Catawba grammar |
| Dictionary | Woccon words; Catawba words |
| Comparative | Woccon–Catawba links |
| Reconstruction | Word parts, Unexplained words, and Suggested words once their pieces are agreed (see below) |

To review is for language workers and admins. Reconstruction is also for linguists, and is the only place they answer. Community members can read Reconstruction: they see the evidence and every decision, but no answer buttons and not who answered what. The server refuses a member's request to change anything but their own name (tested in `scripts/test_word_review.py`). `GET /api/word-review/counts` gives the menu counts.

**The (i) beside each step** says what the step does for the language: every section of Reconstruction (`INTRO` in `pages/Reconstruction.tsx`) and every review list (`tip` where the list is set up). Give a new step one too.

### Reviewing Catawba words

Waiting Catawba words are sorted by how much looking they need (`panel_api/services/catawba_answers.py`), those that matter most for Woccon first (the list, made by `scripts/review_first.py`), then the others that share a meaning with a Woccon word:

| Screen | What lands there | What the reviewer does |
| --- | --- | --- |
| Skim | Every reading agrees (capitals, spaces and punctuation aside), or a recheck of the page found the word as typed, with its meaning | Looks at 24 at a time and taps Wrong on any that don't match. Letters some other reading had differently are underlined. The Approve button at the bottom approves the rest; it waits until every word has been on screen with its picture; a word without a picture stays waiting |
| Choose | Readings differ, the page only had something close, two entries read one printed word differently, the "Catawba" is made of English words, or someone tapped Wrong | Taps the spelling that is printed. Options are shuffled and say nothing about who read what. Where the page only had something close, the meaning is confirmed too, since the box may be on another word. Speck's stress tick over a length dot is stored as `'·` and drawn stacked, as printed (`components/review/Printed.tsx`); choices that turn on a raised mark name it |
| Not sure | Someone couldn't tell | The same card, with the earlier note |
| Find a word | Everything waiting | Search, look closely, correct, approve or reject one at a time |

Every answer is kept in `catawba_answers` (who, when, what it was before) and can be undone. Choosing a spelling sets aside other waiting entries for the same printed word and meaning. The staging sync never overwrites or brings back a word a person has dealt with, and the word engine leaves rejected words out.

The staging files themselves are only changed by hand: save `GET /api/catawba-review/export`, then `python scripts/apply_catawba_answers.py <file>` (dry run; add `--apply`). Test: `python scripts/test_catawba_review.py`.

### Catawba source names

`woccon_language/source_names.json` gives each Catawba source file its author, year and title. The staging sync fills them in where the title is still a file name; a name typed in the Library stays. Add a line there for every new Catawba source (`python scripts/test_source_names.py` fails without it).

### Reconstruction page

`/panel/reconstruction` has the word parts, sounds and joining statements, and the parts and whole Lawson words nobody has explained, with any possible explanation, for everyone who is signed in; community members only read.
Pieces seen in two or more of Lawson's words come first (`strongest` in `word_review.json`), and the menu number counts the ones you haven't answered.

**Settling a piece.** An admin sees everyone's answers on a piece and marks it agreed, not agreed or needs more evidence, always with a reason (`PUT /api/word-review/decision`). No number of answers is required; the box shows how many there are.
It can be undone, others see it once they've answered, and if the piece or its evidence changes it has to be settled again. **Pieces not settled** in the list's menu shows what is left.

**Judging relatives.** Whether a piece's Catawba match is the same word in origin is a question of its own, because a real piece can have a chance match. It is asked in two places and saved once: under **In Catawba and Saraw** in each piece, where it is optional,
and in the **Relatives** list beside Pieces, for people who know Catawba or Siouan but don't want to judge Lawson's words. The list opens on what that person hasn't answered, unsettled matches first; where Catawba uses a different word it asks whether they know a related one.
Answering takes it off that person's list only. An admin settles it there as related, not related or needs more evidence, with a reason. The first two take it off everyone's list and are shown to everyone; the third keeps it open.
It comes back if the match or Lawson's words change. It never settles the piece, holds back a suggested word or counts in the menu number. A match held back for the locked test isn't asked about. The match itself is only changed by hand, in `piece_matches.json`.

**A suggested word is shown only when every piece in it is settled as agreed.** Each part in `suggested_words.json` says which piece it is (`"piece": [piece, meaning]`) or that it is a `"whole word"` from Lawson's or the community list, which needs no agreement.
A part worked out from Catawba isn't a Woccon piece anyone can agree on, so a word with one keeps waiting. The Suggested words tab appears with the first word that is ready.

On each entry a reviewer agrees, disagrees or is unsure (or has an idea about an unexplained word) and can add why, their own reading and a source.

- Only an admin approves or rejects a suggested word (`PUT /api/word-review/decision`, kept in `suggested_word_decisions`). Approved means "regenerated, not recorded by Lawson". It is a record only: the word is not put in the dictionary, because the bot treats dictionary entries as attested. Reviewers see the decision after they answer.
- They see other people's answers on an entry only after saving their own. Admins see them all and can download them as a spreadsheet file.
- Answers are kept in `word_review_answers`, with every version in the audit log. They never change the dictionary or the rules: a person does that.
- Each piece has an **In Catawba and Saraw** block below the Woccon evidence: whether Catawba has the same piece, the recorded words with their source, a Saraw, Likely Saraw or Esaw tag, and what speaks
  against the match. It comes from `woccon_language/piece_matches.json`, which only points at records we hold; the meaning, dialect and collector are read from the record. It is for comparison: a Catawba word is never offered as Woccon.
  Look for records with `python -m woccon_reconstruction.piece_matches --find "tree" --like "yap"`, check the file with `--check`. Test: `python scripts/test_piece_matches.py`.
- Below that is **The older form**: what scholars have published for the word behind it, what that rests on and what is open, from `woccon_language/piece_older_forms.json`. A form has to be in the source it names
  (`python -m woccon_reconstruction.piece_older`). Under it, for the 18 pieces seen in two or more of Lawson's words, is **our draft** (`woccon_language/piece_older_drafts.json`), in its own dashed box and marked for linguists to judge: the form or why there is none, the records it
  rests on, and what is open. The check refuses a draft that claims to be surer than its records allow. Adding either doesn't undo people's answers on the piece. Test: `python scripts/test_piece_older.py`.
- The entries come from `woccon_language/word_review.json`. After changing `part_inventory.json`, `piece_matches.json`, `piece_older_forms.json`, `piece_older_drafts.json`, `suggested_words.json`, `word_parts.json`, `word_divisions.json`, `lawson_print.json`, the rules or the spelling key, run
  `python scripts/build_word_review.py`. It refuses to write a word held back for the locked test. Don't edit the file by hand.
- Lawson's words are shown in Rebecca Fecher's English-Woccon spelling, with the 1709 print in small type where it differs. Both come from `woccon_language/lawson_print.json`;
  the build stops if a word on the page isn't in it. Entry ids keep the older spelling, because answers hang on them.
- **Every word is shown whole.** Each piece lists Lawson's words cut into all their parts, and tapping a part opens its own entry. The cuts are in `woccon_language/word_divisions.json`: which parts a word has comes from
  the scholars (`word_parts.json`), and which letters go with which part is ours. The build stops if the letters don't add up to the word or the file disagrees with `part_inventory.json`.
  A piece is headed by its Woccon spelling (*seunne*), with the worked-out form (*í·suwą*) in small type.
- **Not explained yet** lists the parts left over in words that are otherwise explained (`"open": true` in that file, each with what is known and its source), then the whole words nobody has explained.
- Test: `python scripts/test_word_review.py`.

### Email (invites and password reset)

- **Local dev:** leave `SMTP_HOST` unset (or `EMAIL_MODE=log`). Invite and reset links are printed to the API server log.
- **Production:** set `EMAIL_MODE=smtp` and SMTP credentials. Run `./scripts/setup-panel-email-azure-cli.sh` for SendGrid/M365 env templates and Azure Container App secret commands.
- Set `PANEL_PUBLIC_BASE_URL` to the URL users open in the browser (e.g. `https://your-app.azurecontainerapps.io` — panel is at `/panel/`).

Public routes (no login): `/panel/accept-invite?token=…`, `/panel/forgot-password`, `/panel/reset-password?token=…`

## API overview

All panel routes are under `/api` with `Authorization: Bearer <token>` except login and public auth routes.

- `POST /api/auth/login/json` — `{ email, password }`
- `GET /api/auth/me` — current user (name, role, display_name)
- `PATCH /api/auth/me` — update first/last name
- `GET /api/auth/invite?token=` — preview invitation (public)
- `POST /api/auth/accept-invite` — complete signup (public)
- `POST /api/auth/forgot-password` — request reset email (public)
- `POST /api/auth/reset-password` — set new password (public)
- `GET /api/users` — list users + pending invitations (admin)
- `POST /api/users/invite` — `{ email, role }` (admin)
- `POST /api/users/invitations/{id}/resend` — resend invite (admin)
- `DELETE /api/users/invitations/{id}` — revoke invite (admin)
- `PATCH /api/users/{id}` — `{ role }` (admin)
- `DELETE /api/users/{id}` — deactivate user (admin)
- `POST /api/chat` — `{ conversation, text, about? }`, a random uuid, one message and, for a question about one entry, its `{ kind, id }` (public, limited; see Chat above)
- `POST /api/documents` — multipart file upload
- `POST /api/documents/link` — `{ drive_url, title? }`
- `PATCH /api/documents/{id}` — edit bibliographic citation fields
- `POST /api/admin/documents/{id}/reextract` — admin; page-aware re-extract + locator merge (Library uploads)
- `POST /api/admin/backfill-citations` — admin; re-parse Drive sources cited on canonical rows (`?dry_run=true`, `?export=true`)
- `GET /api/admin/backfill-citations/status` — last citation backfill run status
- `GET /api/pending/rules`, `PATCH /api/pending/rules/{id}`, `POST /api/pending/rules`, bulk approve
- `GET /api/pending/lexicon`, `PATCH /api/pending/lexicon/{id}`, `POST /api/pending/lexicon`, bulk approve
- `GET /api/pending/catawba`, `GET /api/pending/catawba/stats`, `PATCH /api/pending/catawba/{id}`, `POST /api/pending/catawba/bulk` — Catawba comparative lexicon from `catawba_staging/` (never enters the Woccon dictionary)
- Rechecking doubtful words against the page: `scripts/apply_recheck.py` writes the page's spelling, place and meaning into each word's `source_image`. It approves nothing; it only changes what the review screens offer.
- `GET /api/catawba-review?queue=skim|choice|unsure`, `POST /api/catawba-review/answers`, `POST /api/catawba-review/undo`, `GET /api/catawba-review/export` (admin) — the Skim, Choose and Not sure screens
- `GET /api/pending/comparative-links`, `GET /api/pending/comparative-links/stats`, `PATCH /api/pending/comparative-links/{item_key}` — cognate link review queue from `data/catawba_link_review_queue.json`; Approve/Alias writes the decision and immediately updates `woccon_language/cognate_sets/rudes_carter_seed.json` (stats include `seed_pool_size`)
- `POST /api/admin/staging/sync` — admin; register/update library cards from `catawba_staging/` and `drive_staging_local/` JSON; import Catawba pending rows
- `GET /api/rules?category=grammar`, `PATCH /api/rules/{id}`, `PATCH /api/rules/reorder`, `DELETE /api/rules/{id}`
- `GET /api/lexicon?q=...` — paginated list with `teaching_unit`, `word_class`, `lesson_band` filters
- `PATCH /api/lexicon/{id}`, `DELETE /api/lexicon/{id}`
- `GET /api/lexicon/taxonomy`, `/grouped`, `/stats`
- `GET /api/cognate-sets` — filter by `gloss`, `evidence_tier`, `rudes_appendix` (comparative; read-only)
- `GET /api/cognate-sets/{id}` — detail + alignment-linked correspondence examples
- `GET /api/correspondence-rules` — filter by `rule_kind`, `correspondence_status`, `environment`
- `GET /api/correspondence-rules/{id}` — detail + example cognate IDs
- `POST /api/admin/import-comparative` — admin; reloads the Comparative page: Rudes's word sets from `cognate_sets/rudes_carter_seed.json` with the wording, corrections and sounds in `cognate_sets/comparative_page.json` (the engine's sound registry is not shown)

## Grammar rule organization

Each **grammar** rule is tagged with three dimensions (auto-classified on ingest; editable via **Edit tags**):

| Dimension | Examples |
|-----------|----------|
| **Grammar area** | Phonology, Morphology, Syntax, Morphosyntax, Lexicon & word classes, Semantics, Discourse, Historical / comparative |
| **Part of speech** | Noun, verb, pronoun, affix, clause, … |
| **Construction** | Word order (SOV), relative clause, possession, reduplication, agreement, … |

The Rules page groups grammar notes by **grammar area** in the left sidebar, with filters for POS and construction. Re-run classification on all rules: `POST /api/rules/reclassify` (admin).

Committed rules export these fields in `rules_unified.json` under `community_grammar_notes` as `{ text, source_url, citation_short, citation_full, source_page, source_excerpt, provenance_status, grammar_domain, pos_tag, construction_type }`.

## Dictionary / vocabulary organization

Each lexicon entry is tagged for teaching (auto-classified on ingest; editable via **Edit tags**):

| Dimension | Examples |
|-----------|----------|
| **Teaching unit** | Lawson core (1709), kinship, animals, plants & food, numbers, motion, function words, … |
| **Word class** | Noun, verb, pronoun, particle, affix, numeral, … (normalized from extractor POS) |
| **Lesson band** | Lawson core, beginner, intermediate, advanced, reference |

The Dictionary page has three views: **Base vocabulary** (definitive ~209-word list), **All entries** (paginated flat browse), and **By teaching unit** (sidebar groups). Expand a base word to see linked variant attestations from other sources. Tags are set when a word is added or its meaning is edited; a restart only fills in missing ones, so tags set by hand stay (`panel_api/services/lexicon_tags.py`, test `python scripts/test_missing_tags.py`).

### Definitive base vocabulary

The Google Doc **Documentation of Woccon Words** (`WOCCON_BASE_VOCAB_DRIVE_ID`) is the authoritative word list. It appears pinned at the top of **Library** with inline browse and **Sync from Google Doc** (`POST /api/admin/vocab-base/sync`).

- Base entries: `is_base_entry=true`, `source=vocab_base`
- Other attestations link via fuzzy match (`base_entry_id`, `base_match_method`, `base_match_score`)
- Unmatched pending rows appear in Dictionary → To review with **Link to existing word** or **Add to vocabulary**
- Scripts: `python scripts/import_base_vocab.py`, `python scripts/link_lexicon_to_base.py`

Pronunciations from **English-Woccon** (`WOCCON_PRONUNCIATION_DRIVE_ID`) are merged onto base entries when you sync base vocabulary (exact or fuzzy woccon/english match). The pronunciation doc appears in Library as a pronunciation guide.

**Post-sync curation** (`panel_api/services/base_vocab_curation.py`) re-applies durable headword policy after every base sync so Documentation of Woccon Words cannot resurrect duplicate bases:

| Gloss | Primary | Linked alts / notes |
|-------|---------|---------------------|
| wind | `yuh` (Rudes 2000:240) | `Yuncor` (Waccamaw community preference); `Yuh-hor` re-glossed to **wind blowing** |
| ten | `pea` (Rudes/Carter `[pi ~ wi]`) | `soone noponne` (community teaching form + Lawson/Rudes notes), `Sonne` |

Re-run alone: `python scripts/curate_wind_ten_bases.py`. Tests: `python scripts/test_base_vocab_curation.py`.

**Pre-generated Listen clips (Kokoro):** See **[PRONUNCIATION_AUDIO.md](PRONUNCIATION_AUDIO.md)** for batch generation, speakability rules, CAPS stress, and troubleshooting. Clips live in `data/pronunciation_audio/`; panel shows **Listen** when `pronunciation_audio_url` is set on the base entry.

**Local dev port:** If `./run-panel-dev.sh` warns that port 8000 is in use (often Caddy or another app), run `PORT=8003 ./run-panel-dev.sh` so Vite proxies `/api` to the Woccon backend.

API: `GET /api/lexicon/base`, `GET /api/lexicon/{id}/variants`, `GET /api/pending/lexicon?unmatched_only=true`, `POST /api/pending/lexicon/{id}/link-base`, `POST /api/pending/lexicon/{id}/promote-base`.

Committed lexicon exports these fields in `dictionary_unified.json` as `{ woccon, english, pos, teaching_unit, word_class, lesson_band, is_base_entry, base_entry_id, citation_short, citation_full, source_page, source_excerpt, provenance_status, ... }`.

## Bibliographic provenance

Each **source document** in the Library can have Chicago author-date bibliography metadata:

| Field | Purpose |
|-------|---------|
| `short_title` | Shorthand label (e.g. `Koontz 2019`) |
| `authors` | JSON array string, e.g. `["Koontz, Robert L."]` |
| `year`, `pub_title`, `container_title`, `publisher`, `place` | Structured bib fields |
| `citation_text` | Full citation override |

Each **lexicon entry** and **rule note** carries locators when extracted from page-marked PDFs:

| Field | Meaning |
|-------|---------|
| `source_page` / `source_page_end` | Printed page (or range) |
| `source_excerpt` | Surrounding text for verification |
| `provenance_status` | `verified` (excerpt matched), `inferred` (chunk/page only), `missing`, `manual` |

UI shows a collapsed shorthand citation (e.g. `Koontz 2019, p. 42`) with expandable full citation and excerpt on the Dictionary and Grammar rules pages.

Lawson (1709) entries use a seed bibliography (`Lawson 1709`) linked at bootstrap.

### Re-extract and citation backfill

**Library uploads** (`--db`):

1. **Library → Edit citation** — set author, year, full title before or after ingest.
2. **Re-extract with provenance** (Library button or `POST /api/admin/documents/{id}/reextract`) — re-runs page-aware LLM extraction, merges locators into canonical rows, replaces pending rows for that document.
3. `python scripts/backfill_provenance.py --db` — re-extract all non-seed rows in `source_documents` (usually uploaded PDFs only).

**Existing Drive citations** (`--from-citations`) — use when lexicon/rules already have `source_url` from drive_staging / unified JSON but no Library document:

```bash
python3 scripts/backfill_provenance.py --from-citations --dry-run   # list ~16 sources
python3 scripts/backfill_provenance.py --from-citations --text-only --export  # fast: PDF text search only
python3 scripts/backfill_provenance.py --from-citations --export    # LLM re-extract + PDF text search
```

Or `POST /api/admin/backfill-citations?export=true` (runs in background; poll `GET /api/admin/backfill-citations/status`).

Citation backfill **does not create Pending rows** — it updates canonical lexicon/rules in place (`merge_only`). Matches rows by **same Drive file ID + woccon/content**. Canonical notes are often LLM paraphrases, so after LLM merge a **PDF text search pass** fills remaining locators (longest distinctive phrase match). Use `--text-only` to skip LLM and run only that search pass.

Extraction uses the same LLM stack as Drive ingest (`ANTHROPIC_API_KEY` → Claude, else `LOCAL_LLM` → Ollama, else Foundry). Set `REEXTRACT_MODEL` to override. **Scanned PDF OCR** always uses Anthropic vision (`PDF_OCR_*` env vars). Requires `GOOGLE_APPLICATION_CREDENTIALS` for Drive fetch.

### Clean rebuild (Library-first)

When re-ingesting community data with page-level provenance, use the Library pipeline one document at a time — not bulk `drive_ingest.py` → `merge_staging.py`.

**List URLs to reprocess** (16 Drive sources with prior extracted content):

```bash
python scripts/list_reprocess_urls.py
```

Writes `data/reprocess_urls.txt` and `data/reprocess_urls.md`.

**Backup and wipe panel DB** (preserves admin login in `users`):

```bash
python scripts/reset_panel_db.py --backup --wipe
```

Backups go to `data/backups/`. After wipe, set `PANEL_IMPORT_COMMUNITY=false` in `.env` (default) and restart the app. Bootstrap imports Lawson-only lexicon from `dictionary.json` (~141 words) — not community rows from `dictionary_unified.json`.

**Per-document ingest:** Upload → Library shows extraction **progress %** while processing → To review (on Dictionary or Grammar rules), where approving puts it in.

## Workflow

1. **Upload** PDF/txt/docx or paste a Drive or Google Docs link (file shared with service account).
2. **Library** — watch extraction progress (%); **Vision OCR** badge appears when a scanned PDF was transcribed via Claude; edit bibliographic citation; optionally re-extract for page-level provenance.
3. Background job reads the document (pdfplumber for PDFs; Claude vision OCR when pages are sparse) → page-aware `drive_extract.extract_one_file` → pending lexicon + rules with locators.
4. **To review** — add manual entries, edit extracted rows, review citations and duplicate hints, reject, or approve. Approving puts the word or rule straight into the dictionary or the rules, and the bot uses it a moment later. An edit alone waits. Any community language worker or admin can approve; the audit log says who did, and what an updated entry said before.
5. **Dictionary** — browse by teaching unit; edit or delete committed entries (Lawson seed entries cannot be deleted).
6. **Rules** — drag-reorder committed community rules by category; edit or delete rule content and tags.

### Manual entry CRUD (hybrid)

| Action | Where | Result |
|--------|-------|--------|
| **Add** lexicon or rule | To review → Add entry | Row in pending queue (`provenance_status: manual`); goes in when approved |
| **Edit** before approval | To review → Edit | Content/tags/locators; status becomes `modified` when content changes |
| **Edit** approved data | Dictionary or Rules → Edit | Changed at once, for the bot too |
| **Delete** approved data | Dictionary or Rules → Delete | Removed at once, for the bot too (Lawson lexicon entries return 409) |

Legacy structured phonology/morphology in `rules.json` remain read-only via `GET /api/rules/legacy`.
