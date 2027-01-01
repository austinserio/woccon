"""Compare the Cloudflare offline copy's API answers with the real app's.

    python3 scripts/check_public_copy.py --real http://127.0.0.1:8030 \
        --copy https://woccon.austinserio.com

The copy is reached with the preview cookie, so this works while UIC is up. Every public
endpoint the Rules, Dictionary and Comparative pages call is requested with a spread of
filters, searches (taken from the data itself), sorts and pages, and the JSON is compared.

Rows that tie on every sort column may come back in a different order: Postgres leaves ties
unordered, so two separate queries can legitimately disagree, and that counts as the same.
Exit status: 0 = identical, 1 = content differs, 2 = order differs beyond ties.
Standard library only, so it runs anywhere.
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

COOKIE = "woccon_copy=1"


def get(base: str, path: str, cookie: str | None = None):
    req = urllib.request.Request(base.rstrip("/") + path, headers={"User-Agent": "woccon-copy-check/1"})
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        body = e.read()
        status = e.code
    try:
        return status, json.loads(body)
    except ValueError:
        return status, body


def items_of(v):
    if isinstance(v, dict) and isinstance(v.get("items"), list):
        return v["items"]
    if isinstance(v, list) and all(isinstance(x, dict) and "id" in x for x in v):
        return v
    return None


def flatten_groups(v):
    """Grouped endpoints: compare group headers and member order separately."""
    if isinstance(v, list) and v and isinstance(v[0], dict) and ("entries" in v[0] or "rules" in v[0]):
        key = "entries" if "entries" in v[0] else "rules"
        heads = [{k: g[k] for k in g if k != key} for g in v]
        members = [m for g in v for m in g[key]]
        return heads, members
    return None


def compare(a, b) -> str:
    """'same', 'order' or 'content'."""
    if a == b:
        return "same"
    ga, gb = flatten_groups(a), flatten_groups(b)
    if ga and gb:
        if ga[0] != gb[0]:
            return "content"
        a_items, b_items = ga[1], gb[1]
    else:
        a_items, b_items = items_of(a), items_of(b)
        if a_items is None or b_items is None:
            return "content"
        if isinstance(a, dict):
            rest_a = {k: v for k, v in a.items() if k != "items"}
            rest_b = {k: v for k, v in b.items() if k != "items"}
            if rest_a != rest_b:
                return "content"
    by_id_a = {x["id"]: x for x in a_items}
    by_id_b = {x["id"]: x for x in b_items}
    if by_id_a.keys() != by_id_b.keys() or len(a_items) != len(b_items):
        return "order" if len(a_items) == len(b_items) else "content"
    if any(by_id_a[k] != by_id_b[k] for k in by_id_a):
        return "content"
    return "order"


# Sort keys of the endpoints whose order comes from SQL ORDER BY. Rows with equal keys are
# unordered in Postgres, so a different order among them is not a difference.
def _nl(v):
    return (v is None, v if v is not None else "")


SORT_KEYS = {
    "default": lambda x: (_nl(x.get("teaching_unit")), _nl(x.get("lesson_band")), x.get("woccon")),
    "english": lambda x: x.get("english"),
    "woccon": lambda x: x.get("woccon"),
    "base": lambda x: (x.get("sort_order") is None, x.get("sort_order") or 0, x.get("woccon")),
    "rules": lambda x: (_nl(x.get("grammar_domain")), x.get("sort_order")),
    "catawba": lambda x: x.get("catawba"),
    "catawba_english": lambda x: x.get("english"),
}


def sort_key_for(path: str):
    if path.startswith("/api/rules"):
        return SORT_KEYS["rules"]
    if path.startswith("/api/pending/catawba"):
        return SORT_KEYS["catawba_english" if "sort=english" in path else "catawba"]
    if "sort=english" in path:
        return SORT_KEYS["english"]
    if "sort=woccon" in path or path.endswith("/variants"):
        return SORT_KEYS["woccon"]
    if path.startswith("/api/lexicon/base") or "view=base" in path:
        return SORT_KEYS["base"]
    return SORT_KEYS["default"]


def only_ties(path, a, b) -> bool:
    fa, fb = flatten_groups(a), flatten_groups(b)
    ia, ib = (fa[1], fb[1]) if fa and fb else (items_of(a), items_of(b))
    key = sort_key_for(path)
    try:
        return [key(x) for x in ia] == [key(x) for x in ib]
    except Exception:
        return False


def build_paths(real: str) -> list[str]:
    _, lex = get(real, "/api/lexicon?dedupe=false&page_size=200")
    words = []
    for it in (lex or {}).get("items", [])[:200:9]:
        for field in ("woccon", "english"):
            w = (it.get(field) or "").strip()
            if w:
                words.append(w[: max(2, len(w) // 2)])
    words = sorted(set(words))[:20] + ["a", "E", "zz-none", "%", "_", "ee"]
    _, tax = get(real, "/api/lexicon/taxonomy")
    units = [u["id"] for u in (tax or {}).get("teaching_units", [])][:6]
    classes = [w["id"] for w in (tax or {}).get("word_classes", [])][:4]
    bands = [b["id"] for b in (tax or {}).get("lesson_bands", [])]
    _, rtax = get(real, "/api/rules/taxonomy")
    pos_tags = [p["id"] for p in (rtax or {}).get("pos_tags", [])][:4]

    paths = [
        "/api/auth/me", "/api/lexicon/taxonomy", "/api/lexicon/stats", "/api/rules/taxonomy",
        "/api/rules/stats?category=grammar", "/api/pending/catawba/stats",
        "/api/lexicon/grouped", "/api/lexicon/grouped?dedupe=false",
        "/api/lexicon/base", "/api/lexicon/base?sort=woccon", "/api/lexicon/base?sort=english",
        "/api/lexicon/base?page_size=50&page=2",
        "/api/rules/grouped", "/api/rules/grouped?category=grammar", "/api/rules", "/api/rules?category=grammar",
        "/api/cognate-sets", "/api/cognate-sets?page=2", "/api/correspondence-rules",
        "/api/pending/catawba/dictionary", "/api/pending/catawba/dictionary?sort=english",
        "/api/pending/catawba/dictionary?dialect=nope",
    ]
    # Only approved words are public: both must refuse the rest, in the same words.
    paths += [f"/api/pending/catawba/dictionary?status={s}" for s in ("pending", "rejected", "signed_in", "")]
    for d in ("catawba", "saraw", "saraw_marked", "saraw_speaker"):
        paths += [f"/api/pending/catawba/dictionary?dialect={d}", f"/api/pending/catawba/dictionary?dialect={d}&q=water"]
    # Catawba forms searched for as printed, and with their marks left out.
    _, cat = get(real, "/api/pending/catawba/dictionary?page_size=500")
    for it in (cat or {}).get("items", [])[::40]:
        form = (it.get("catawba") or "").strip()
        bare = "".join(c for c in unicodedata.normalize("NFD", form) if c.isascii() and c.isalpha())
        for w in {form, bare} - {""}:
            paths.append(f"/api/pending/catawba/dictionary?dialect=catawba&q={urllib.parse.quote(w)}")
            paths.append(f"/api/lexicon?q={urllib.parse.quote(w)}")
    for page in (1, 2, 3, 12):
        paths.append(f"/api/lexicon?page={page}")
        paths.append(f"/api/lexicon?page={page}&dedupe=false&page_size=100")
    for s in ("english", "woccon"):
        paths.append(f"/api/lexicon?sort={s}&page_size=200")
    for v in ("base", "unlinked"):
        paths.append(f"/api/lexicon?view={v}&page_size=200")
    for w in words:
        enc = urllib.parse.quote(w)
        paths += [
            f"/api/lexicon?q={enc}&page_size=200",
            f"/api/lexicon/grouped?q={enc}",
            f"/api/lexicon/base?q={enc}",
            f"/api/rules/grouped?q={enc}",
            f"/api/pending/catawba/dictionary?q={enc}",
            f"/api/cognate-sets?gloss={enc}",
        ]
    for u in units:
        paths.append(f"/api/lexicon?teaching_unit={u}&page_size=200")
    for c in classes:
        paths.append(f"/api/lexicon/grouped?word_class={c}")
    for b in bands:
        paths.append(f"/api/lexicon/grouped?lesson_band={b}")
    for p in pos_tags:
        paths.append(f"/api/rules/grouped?pos_tag={p}")
    for it in (lex or {}).get("items", [])[:200:25]:
        paths.append(f"/api/lexicon/{it['id']}")
        if it.get("is_base_entry"):
            paths.append(f"/api/lexicon/{it['id']}/variants")
        elif it.get("base_entry_id"):
            paths.append(f"/api/lexicon/{it['base_entry_id']}/variants")
    _, cog = get(real, "/api/cognate-sets?page_size=200")
    cog_items = (cog or {}).get("items", []) if isinstance(cog, dict) else []
    for it in cog_items[::15]:
        paths.append(f"/api/cognate-sets/{it['id']}")
    for tier in sorted({it.get("evidence_tier") for it in cog_items if it.get("evidence_tier")}):
        paths.append(f"/api/cognate-sets?evidence_tier={urllib.parse.quote(tier)}")
    for app in sorted({it.get("rudes_appendix") for it in cog_items if it.get("rudes_appendix") is not None}):
        paths.append(f"/api/cognate-sets?rudes_appendix={app}")
    _, cor = get(real, "/api/correspondence-rules?page_size=200")
    cor_items = (cor or {}).get("items", []) if isinstance(cor, dict) else []
    for it in cor_items[::15]:
        paths.append(f"/api/correspondence-rules/{it['id']}")
    for kind in sorted({it.get("rule_kind") for it in cor_items if it.get("rule_kind")}):
        paths.append(f"/api/correspondence-rules?rule_kind={urllib.parse.quote(kind)}")
    for st in sorted({it.get("correspondence_status") for it in cor_items if it.get("correspondence_status")}):
        paths.append(f"/api/correspondence-rules?correspondence_status={urllib.parse.quote(st)}")
    paths += ["/api/correspondence-rules?page=2&page_size=20", "/api/cognate-sets?page=2&page_size=20"]
    for page in (1, 3):
        paths.append(f"/api/pending/catawba/dictionary?status=approved&page={page}")
    paths.append("/api/pending/catawba/dictionary?page_size=500&sort=english")
    paths += ["/api/lexicon/not-a-real-id", "/api/lexicon/not-a-real-id/variants", "/api/cognate-sets/nope"]
    return paths


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", required=True)
    ap.add_argument("--copy", required=True)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    paths = build_paths(args.real)
    tally = {"same": 0, "order": 0, "content": 0}
    for p in paths:
        sa, a = get(args.real, p)
        sb, b = get(args.copy, p, COOKIE)
        # A refused filter only has to be refused by both; the wording is FastAPI's own.
        result = "content" if sa != sb else "same" if sa == 422 else compare(a, b)
        if result == "order" and only_ties(p, a, b):
            result = "same"
        tally[result] += 1
        if result != "same":
            print(f"{result.upper():8} {p}  (real {sa}, copy {sb})")
            if args.verbose and result == "content":
                print("   real:", json.dumps(a)[:400])
                print("   copy:", json.dumps(b)[:400])
    print(f"checked {len(paths)} requests: {tally['same']} same, {tally['order']} order-only, {tally['content']} different")
    return 1 if tally["content"] else (2 if tally["order"] else 0)


if __name__ == "__main__":
    sys.exit(main())
