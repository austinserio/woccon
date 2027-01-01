#!/usr/bin/env python3
"""The Comparative page says what the printed sets say: every set has its wording, every sound is really in its example words, and a
reload replaces the page in one go. Uses a throwaway database."""
import os
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"

from panel_api.db import CognateRuleExample, CognateSet, CorrespondenceRule, get_session_factory, init_db  # noqa: E402
from panel_api.routes.comparative import list_cognate_sets, list_correspondence_rules  # noqa: E402
from panel_api.services.comparative_import import PAGE, import_comparative_all, page_sets, page_sounds  # noqa: E402
from woccon_reconstruction.comparative_utils import load_cognate_sets, load_json  # noqa: E402

nfc = lambda t: unicodedata.normalize("NFC", t or "")
page, seed = load_json(PAGE), {s["id"]: s for s in load_cognate_sets()}
sets = {s["id"]: s for s in page_sets()}
assert set(page["sets"]) == set(sets) == set(seed) - set(page["left_out"]), "a set without wording, or wording without a set"
assert set(page["not_rudes"]) <= set(sets) and all(s["rudes_appendix"] for s in sets.values())
for s in sets.values():
    text = " ".join(str(v) for v in s.values())
    assert "?" not in (s["woccon_reconstituted"] or "") + (s["catawba_form"] or ""), s
    assert not any(w in text for w in ("Panel ", "alias", "Linked from", "primary unchanged")), s
    assert s["lawson_form"] != s["lawson_form_corrected"], s
    if s["rudes_appendix"] == 4:
        assert s["catawba_form"] is None, f"Rudes gives no Catawba match for {s['gloss']}"
for r in page_sounds():
    assert r["examples"] and r["source"] and r["text"], r
    for w, c, ids in r["sets"]:
        for n in ids.split():
            s = sets["rudes2000_app{}_{:03d}".format(*map(int, n.split(".")))]
            for want, form in ((w, s["woccon_reconstituted"]), (c, s["catawba_form"])):
                want, form = nfc(want), nfc(form)
                assert form.startswith(want[1:]) if want[0] == "^" else want in form, f"{r['id']}: no {want} in {form} ({s['gloss']})"

init_db()
db = get_session_factory()()
for _ in range(2):
    import_comparative_all(db)
    db.commit()
assert db.query(CognateSet).count() == len(sets) == 81 and db.query(CorrespondenceRule).count() == len(page["sounds"])
assert db.query(CognateRuleExample).count() == sum(len(r["examples"]) for r in page_sounds())
out = list_cognate_sets(db, gloss=None, evidence_tier=None, rudes_appendix=None, page=1, page_size=100)
assert out.total == 81 and [s for s in out.items if s.gloss == "bottle"][0].woccon_reconstituted == "wátapi"
rules = list_correspondence_rules(db, rule_kind="differs", correspondence_status=None, environment=None, page=1, page_size=100).items
assert all(r.examples for r in rules) and "blankets: ruyú·ne·ʔ, Catawba nú·ne·ʔ" in {r.id: r for r in rules}["wc_r_n"].examples
print(f"comparative page ok: {len(sets)} sets, {len(page['sounds'])} sounds")
