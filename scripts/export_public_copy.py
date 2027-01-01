"""Export the public parts of WocconWaker for the Cloudflare offline copy.

Runs inside the app (same code and database as production), e.g. on UIC:

    docker compose exec -T app python scripts/export_public_copy.py --out /tmp/woccon-copy

It writes:
  OUT/data.sql          D1 schema + rows. Each row stores the exact JSON the public API returns
                        (built with the app's own serializers), the columns the API filters on,
                        and its position in each of the API's sort orders, taken from Postgres
                        itself. The Worker filters and pages; it never sorts or reformats.
  OUT/assets/panel/     the panel build the app is serving (panel/dist)
  OUT/assets/_copy/     pronunciation clips (named by content hash) and built.json

Only public endpoints are exported: Rules, Dictionary (incl. Catawba), Comparative,
pronunciation audio. Nothing behind sign-in is written: of the Catawba words only approved ones are
read, so waiting words and the sources kept for signed-in people never reach Cloudflare.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

# The app's own folder (in the container: /app). The nightly refresh copies this script into the
# running container and sets WOCCON_APP_ROOT, so it uses that build's code and data paths.
APP_ROOT = Path(os.environ.get("WOCCON_APP_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(APP_ROOT))
os.chdir(APP_ROOT)  # relative paths in the app: woccon_language/*.json, data/pronunciation_audio

from sqlalchemy import func  # noqa: E402

from panel_api.db import (  # noqa: E402
    CanonicalLexicon,
    CanonicalRule,
    CognateRuleExample,
    CognateSet,
    CorrespondenceRule,
    PendingCatawbaLexicon,
    get_session_factory,
    init_db,
)
from panel_api.lexicon_taxonomy import TEACHING_UNITS, unit_label  # noqa: E402
from panel_api.routes import comparative as comparative_routes  # noqa: E402
from panel_api.routes import lexicon as lexicon_routes  # noqa: E402
from panel_api.routes import pending as pending_routes  # noqa: E402
from panel_api.routes import rules as rules_routes  # noqa: E402
from panel_api.services.plain_search import plain  # noqa: E402
from panel_api.services.pronunciation_audio import get_pronunciation_audio_dir, load_manifest  # noqa: E402
from panel_api.services.serializers import (  # noqa: E402
    canonical_lexicon_out,
    canonical_rule_out,
    pending_catawba_out,
)
from panel_api.taxonomy import GRAMMAR_DOMAINS, label_for  # noqa: E402

SCHEMA = """
DROP TABLE IF EXISTS lexicon;
DROP TABLE IF EXISTS rules;
DROP TABLE IF EXISTS cognate_sets;
DROP TABLE IF EXISTS correspondence_rules;
DROP TABLE IF EXISTS catawba;
DROP TABLE IF EXISTS fixed;
CREATE TABLE lexicon (
  id TEXT PRIMARY KEY, json TEXT NOT NULL,
  woccon_l TEXT, woccon_p TEXT, english_l TEXT, pos_l TEXT, source TEXT,
  teaching_unit TEXT, word_class TEXT, lesson_band TEXT,
  is_base INTEGER NOT NULL, base_entry_id TEXT,
  r_default INTEGER, r_base INTEGER, r_woccon INTEGER, r_english INTEGER
);
CREATE TABLE rules (
  id TEXT PRIMARY KEY, json TEXT NOT NULL,
  category TEXT, grammar_domain TEXT, pos_tag TEXT, construction_type TEXT,
  content_l TEXT, content_normalized_l TEXT, r_default INTEGER
);
CREATE TABLE cognate_sets (
  id TEXT PRIMARY KEY, json_list TEXT NOT NULL, json_detail TEXT NOT NULL,
  gloss_l TEXT, evidence_tier TEXT, rudes_appendix INTEGER, r_default INTEGER
);
CREATE TABLE correspondence_rules (
  id TEXT PRIMARY KEY, json_list TEXT NOT NULL, json_detail TEXT NOT NULL,
  rule_kind TEXT, correspondence_status TEXT, environment TEXT, r_default INTEGER
);
CREATE TABLE catawba (
  id TEXT PRIMARY KEY, json TEXT NOT NULL, status TEXT, source_document_id TEXT,
  catawba_l TEXT, catawba_p TEXT, english_l TEXT, woccon_cited_l TEXT, woccon_cited_p TEXT,
  dialect TEXT, r_catawba INTEGER, r_english INTEGER
);
CREATE TABLE fixed (k TEXT PRIMARY KEY, json TEXT NOT NULL);
"""


def lower(s):
    # Postgres ILIKE folds case with the database locale; Python's lower() is the closest match.
    # The Worker lowercases the search text the same way and uses LIKE on these columns.
    return None if s is None else s.lower()


def dump(model) -> str:
    if hasattr(model, "model_dump"):
        model = model.model_dump(mode="json")
    return json.dumps(model, ensure_ascii=False, separators=(",", ":"))


def sql_value(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def insert(table: str, row: dict) -> str:
    cols = ", ".join(row.keys())
    vals = ", ".join(sql_value(v) for v in row.values())
    return f"INSERT INTO {table} ({cols}) VALUES ({vals});"


def ranks(query) -> dict:
    return {r.id: i for i, r in enumerate(query.all())}


def export_lexicon(db, out: list) -> int:
    base_q = db.query(CanonicalLexicon)
    rows = base_q.all()
    ctx = lexicon_routes._lexicon_batch_context(db, rows)
    r_default = ranks(
        lexicon_routes._lexicon_query(
            db, q=None, teaching_unit=None, word_class=None, lesson_band=None,
            source=None, pos=None, view=None, dedupe=False,
        )
    )
    r_base = ranks(
        db.query(CanonicalLexicon).order_by(
            CanonicalLexicon.sort_order.asc().nulls_last(), CanonicalLexicon.woccon
        )
    )
    r_woccon = ranks(db.query(CanonicalLexicon).order_by(CanonicalLexicon.woccon))
    r_english = ranks(db.query(CanonicalLexicon).order_by(CanonicalLexicon.english))
    for r in rows:
        obj = canonical_lexicon_out(
            db, r, include_variant_count=bool(r.is_base_entry),
            doc_cache=ctx["doc_cache"], variant_counts=ctx["variant_counts"],
            variants_by_base=ctx["variants_by_base"],
        )
        out.append(insert("lexicon", {
            "id": r.id, "json": dump(obj),
            "woccon_l": lower(r.woccon), "woccon_p": plain(r.woccon), "english_l": lower(r.english), "pos_l": lower(r.pos),
            "source": r.source, "teaching_unit": r.teaching_unit, "word_class": r.word_class,
            "lesson_band": r.lesson_band, "is_base": bool(r.is_base_entry),
            "base_entry_id": r.base_entry_id,
            "r_default": r_default[r.id], "r_base": r_base[r.id],
            "r_woccon": r_woccon[r.id], "r_english": r_english[r.id],
        }))
    # Plain single-entry form (GET /lexicon/{id}) has no variant counts.
    return len(rows)


def export_rules(db, out: list) -> int:
    rows = db.query(CanonicalRule).all()
    r_default = ranks(
        rules_routes._rule_query(
            db, category=None, grammar_domain=None, pos_tag=None, construction_type=None, q=None
        )
    )
    for r in rows:
        out.append(insert("rules", {
            "id": r.id, "json": dump(canonical_rule_out(db, r)),
            "category": r.category, "grammar_domain": r.grammar_domain, "pos_tag": r.pos_tag,
            "construction_type": r.construction_type,
            "content_l": lower(r.content), "content_normalized_l": lower(r.content_normalized),
            "r_default": r_default[r.id],
        }))
    return len(rows)


def export_comparative(db, out: list) -> tuple[int, int]:
    sets = db.query(CognateSet).order_by(CognateSet.rudes_appendix, CognateSet.rudes_item).all()
    for i, s in enumerate(sets):
        examples = db.query(CognateRuleExample).filter(CognateRuleExample.cognate_set_id == s.id).all()
        out.append(insert("cognate_sets", {
            "id": s.id,
            "json_list": dump(comparative_routes._cognate_out(s)),
            "json_detail": dump(comparative_routes._cognate_out(s, examples)),
            "gloss_l": lower(s.gloss), "evidence_tier": s.evidence_tier,
            "rudes_appendix": s.rudes_appendix, "r_default": i,
        }))
    rules = db.query(CorrespondenceRule).order_by(CorrespondenceRule.rule_kind, CorrespondenceRule.id).all()
    shown = comparative_routes.examples_of(db, [r.id for r in rules])
    for i, r in enumerate(rules):
        row = dump(comparative_routes._rule_out(r, shown[r.id]))
        out.append(insert("correspondence_rules", {
            "id": r.id,
            "json_list": row,
            "json_detail": row,
            "rule_kind": r.rule_kind, "correspondence_status": r.correspondence_status,
            "environment": r.environment, "r_default": i,
        }))
    return len(sets), len(rules)


def export_catawba(db, out: list) -> int:
    # Approved words only: the app asks for a sign-in before showing any other status.
    approved = db.query(PendingCatawbaLexicon).filter(PendingCatawbaLexicon.status == "approved")
    rows = approved.all()
    r_cat = ranks(approved.order_by(PendingCatawbaLexicon.catawba.asc()))
    r_eng = ranks(approved.order_by(PendingCatawbaLexicon.english.asc()))
    for r in rows:
        out.append(insert("catawba", {
            "id": r.id, "json": dump(pending_catawba_out(db, r)), "status": r.status,
            "source_document_id": r.source_document_id,
            "catawba_l": lower(r.catawba), "catawba_p": plain(r.catawba), "english_l": lower(r.english),
            "woccon_cited_l": lower(r.woccon_cited), "woccon_cited_p": plain(r.woccon_cited),
            "dialect": r.dialect,
            "r_catawba": r_cat[r.id], "r_english": r_eng[r.id],
        }))
    return len(rows)


def export_fixed(db, out: list) -> None:
    fixed = {
        "lexicon/stats": lexicon_routes.lexicon_stats(db),
        "lexicon/taxonomy": lexicon_routes.get_lexicon_taxonomy(),
        "rules/taxonomy": rules_routes.get_taxonomy(),
        "pending/catawba/stats": pending_routes.pending_catawba_stats(db, user=None),
    }
    for (cat,) in db.query(CanonicalRule.category).distinct().all():
        if cat:
            fixed[f"rules/stats?category={cat}"] = rules_routes.rule_stats(db, category=cat)
    units = [{"id": u["id"], "label": u["label"]} for u in TEACHING_UNITS]
    known = {u["id"] for u in units}
    for (u,) in db.query(CanonicalLexicon.teaching_unit).distinct().all():
        key = u or "other"
        if key not in known:
            units.append({"id": key, "label": unit_label(key)})
            known.add(key)
    fixed["_units"] = units
    domains = [{"id": d["id"], "label": d["label"]} for d in GRAMMAR_DOMAINS]
    known = {d["id"] for d in domains}
    for (d,) in db.query(CanonicalRule.grammar_domain).distinct().all():
        key = d or "other"
        if key not in known:
            domains.append({"id": key, "label": label_for(GRAMMAR_DOMAINS, key)})
            known.add(key)
    fixed["_domains"] = domains
    for k, v in fixed.items():
        out.append(insert("fixed", {"k": k, "json": dump(v)}))


def export_audio(assets: Path) -> dict:
    """Copy clips under hashed names; return filename/hash -> asset maps for the Worker."""
    src = get_pronunciation_audio_dir()
    dest = assets / "_copy" / "audio"
    dest.mkdir(parents=True, exist_ok=True)
    by_name, by_hash = {}, {}
    if src.is_dir():
        for f in sorted(src.glob("*.mp3")):
            name = hashlib.sha1(f.name.encode("utf-8")).hexdigest() + ".mp3"
            shutil.copyfile(f, dest / name)
            by_name[f.name] = name
        manifest = load_manifest(src)
        for h, entry in (manifest.get("entries") or {}).items():
            fn = isinstance(entry, dict) and entry.get("filename")
            if fn and fn in by_name:
                by_hash[h] = by_name[fn]
    return {"by_name": by_name, "by_hash": by_hash}


def export_bot(db, assets: Path) -> dict:
    """Data for the offline Messenger bot (cloudflare/bot.js), taken from the bot's own code.

    The lexicon and rules are the live bot's snapshot (build_language_snapshot); the RAG chunks
    come from WocconAssistant._build_rag_corpus; prompts and model settings are captured from
    the Python methods themselves, so the Worker sends the model exactly what the app would.
    Pronunciation answers are resolved here per lexicon entry with messenger_pronunciation.
    """
    import types
    from collections import deque

    import messenger_pronunciation as mp
    import woccon_llama_integration as wli
    import word_answers as wa
    from panel_api.services.language_snapshot import build_language_snapshot
    from woccon_guard_rail import WocconFactValidator

    dictionary, rules = build_language_snapshot(db)
    lexicon = dictionary.get("lexicon", [])
    holder = types.SimpleNamespace(dictionary=dictionary, rules=rules, ctx_turns=6)
    documented, chunks = wli.WocconAssistant._build_rag_corpus(holder)
    idf = wli._idf(chunks)

    # Prompts: build with a placeholder for the documents, so the Worker fills in its own.
    placeholder = "\u0000DOCS\u0000"
    sys_docs = wli.WocconAssistant._build_prompt(holder, "q", [placeholder], deque())[0]["content"]
    sys_nodocs = wli.WocconAssistant._build_prompt(holder, "q", [], deque())[0]["content"]
    captured = {}
    real_llm = wli.llm_chat
    wli.llm_chat = lambda model, messages, options=None: captured.update(m=messages, o=options) or {
        "message": {"content": "x"}}
    try:
        holder._strict_verify = lambda t, a, b: t
        holder._verify_classification = lambda t: t
        holder._get_contextual_params = types.MethodType(wli.WocconAssistant._get_contextual_params, holder)
        holder.default_model_params = {
            "temperature": 0.3, "top_p": 0.9, "repeat_penalty": 1.1, "seed": 42, "num_predict": 1000,
            "stop": ["User:", "Human:", "Q:", "Question:"], "frequency_penalty": 0.2,
            "presence_penalty": 0.1,
        }
        holder.model = "llama3:8b"
        wli.WocconAssistant._generate_contextual_general_response(holder, "q", deque())
        sys_general = captured["m"][0]["content"]
        params = {k: holder._get_contextual_params(k) for k in ("documented", "general")}
    finally:
        wli.llm_chat = real_llm

    # Pronunciation: resolve each entry exactly as the bot does once it has found it.
    pron = []
    real_find = mp.find_lexicon_entry
    try:
        for e in lexicon:
            mp.find_lexicon_entry = lambda lex, t, _e=e: _e
            r = mp.resolve_pronunciation_response(lexicon, "x")
            if r and r.get("pronunciation"):
                r["display_guide"] = mp.primary_pronunciation_guide(r["pronunciation"]) or r["pronunciation"]
            pron.append(r)
    finally:
        mp.find_lexicon_entry = real_find
    pq = [mp._pronunciation_quality(e) for e in lexicon]

    validator = WocconFactValidator("woccon_language/dictionary.json", "woccon_language/rules.json")
    diacritic = validator.validate_diacritical_claims("cedilla")
    phonology = validator.validate_phonology_claims("sound \u00e7")

    slim = [
        {k: e.get(k) for k in ("woccon", "english", "pronunciation", "is_base_entry")}
        | {"source": wa.source_of(e), "guide": (p or {}).get("pronunciation") or ""}
        for e, p in zip(lexicon, pron)
    ]
    # Precomputed with the bot's own tokenizer so the Worker does no per-chunk work (CPU budget).
    word_index, stem_index = {}, {}
    for i, chunk in enumerate(chunks):
        for w in set(wli._words(chunk)):
            word_index.setdefault(w, []).append(i)
            st = wli._stem(w)
            if not stem_index.get(st) or stem_index[st][-1] != i:
                stem_index.setdefault(st, []).append(i)

    def gloss_stems(text):
        return sorted({wli._stem(w) for w in wli._words(text or "")} - wli._QUERY_STOPWORDS)

    chunk_gloss = [None if wli._gloss(c) is None else gloss_stems(wli._gloss(c)) for c in chunks]
    lex_gloss = [wa.gloss_keys(e.get("english") or "") for e in lexicon]
    bot = {
        "lexicon": slim, "documented": sorted(documented), "chunks": chunks, "idf": idf,
        "index": word_index, "stem_index": stem_index, "chunk_gloss": chunk_gloss, "lex_gloss": lex_gloss,
        "prompts": {"docs": sys_docs, "nodocs": sys_nodocs, "general": sys_general, "placeholder": placeholder},
        "params": params,
        "validator": {
            "diacritic_invalid": not diacritic.get("is_valid", True),
            "diacritic_response": diacritic.get("suggested_response"),
            "phonology_response": phonology.get("suggested_response"),
        },
    }
    (assets / "_copy" / "bot.json").write_text(json.dumps(bot, ensure_ascii=False), encoding="utf-8")
    # Pronunciation answers are only loaded for pronunciation questions.
    (assets / "_copy" / "bot-pron.json").write_text(
        json.dumps({"pq": pq, "pron": pron}, ensure_ascii=False), encoding="utf-8")
    return {"bot_lexicon": len(slim), "bot_chunks": len(chunks)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--as-of", help="data date to show (ISO, UTC) when exporting from an older backup")
    ap.add_argument("--panel-dist", default=str(APP_ROOT / "panel" / "dist"))
    args = ap.parse_args()
    out_dir = Path(args.out).resolve() if Path(args.out).is_absolute() else Path(os.environ.get("PWD", ".")) / args.out
    if out_dir.exists():
        shutil.rmtree(out_dir)
    assets = out_dir / "assets"
    (assets / "_copy").mkdir(parents=True)

    dist = Path(args.panel_dist)
    if not (dist / "index.html").is_file():
        print(f"panel build not found at {dist}", file=sys.stderr)
        return 1
    shutil.copytree(dist, assets / "panel")

    init_db()
    db = get_session_factory()()
    try:
        sql = [SCHEMA.strip()]
        counts = {
            "lexicon": export_lexicon(db, sql),
            "rules": export_rules(db, sql),
            "catawba": export_catawba(db, sql),
        }
        counts["cognate_sets"], counts["correspondence_rules"] = export_comparative(db, sql)
        export_fixed(db, sql)
        audio = export_audio(assets)
        counts.update(export_bot(db, assets))
        counts["audio"] = len(audio["by_name"])
        built = {
            "builtAt": args.as_of or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "counts": counts,
        }
        sql.append(insert("fixed", {"k": "_audio", "json": dump(audio)}))
        sql.append(insert("fixed", {"k": "_built", "json": dump(built)}))
        (out_dir / "data.sql").write_text("\n".join(sql) + "\n", encoding="utf-8")
        (assets / "_copy" / "built.json").write_text(json.dumps(built), encoding="utf-8")
        print(json.dumps(built))
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
