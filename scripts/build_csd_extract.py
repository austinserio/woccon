#!/usr/bin/env python3
"""Pull the Catawba, Woccon and Proto-Siouan-Catawban evidence out of the Comparative Siouan Dictionary.

    python -I scripts/build_csd_extract.py          # writes woccon_language/csd_catawban.json

Input (git-ignored): data/csd_2015/cldf/ is csd_dataset.cldf.zip from cdstar.eva.mpg.de; data/csd_2015/pages/
holds the entry pages from the Internet Archive, for the editors' comments the data file lacks.
Comparative evidence only: Catawba is not Woccon, and nothing here is vocabulary to teach.
"""
import csv
import html
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/csd_2015"
KEEP = {"psc": "proto_siouan_catawban", "psi": "proto_siouan", "pca": "proto_catawban", "ca": "catawba", "wo": "woccon"}


def comment(n):
    f = SRC / f"pages/{n}.html"
    if not f.exists():
        return None
    s = re.sub(r"(?s)<(script|style)\b.*?</\1>", "", f.read_text(encoding="utf-8"))
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))
    m = re.search(r"General comment (.*?)(?: Other languages | Icon size | GeoJSON )", s)
    return re.sub(r"\s+([,.;:])", r"\1", m[1]).strip() if m else None


def main():
    by = defaultdict(list)
    for f in (SRC / "cldf").glob("*.csv"):
        for r in csv.DictReader(open(f, encoding="utf-8-sig")):
            by[int(r["Parameter_ID"])].append(r)
    out = []
    for n, rows in sorted(by.items()):
        has = {r["Language_ID"] for r in rows}
        extra = (SRC / f"pages/{n}.html").exists()
        if not has & {"psc", "pca", "ca", "wo"} and not extra:
            continue
        e = {"id": n, "gloss": rows[0]["Parameter_name"]}
        for lang, name in KEEP.items():
            v = [r["Value"] + (f" [{r['Source']}]" if r["Source"] else "") for r in rows if r["Language_ID"] == lang]
            if v:
                e[name] = v
        c = comment(n)
        if c:
            e["editors_comment"] = c
        out.append(e)
    doc = {
        "about": "Entries of the Comparative Siouan Dictionary with a Catawba, Woccon or Proto-Siouan-Catawban form, plus a few others checked for Woccon words. Comparative evidence, not teaching vocabulary. Proto-Siouan is a sister of Proto-Catawban, not Woccon's ancestor.",
        "citation": "Rankin, Robert L. & Carter, Richard T. & Jones, A. Wesley & Koontz, John E. & Rood, David S. & Hartmann, Iren (eds.) 2015. Comparative Siouan Dictionary. Leipzig: Max Planck Institute for Evolutionary Anthropology. https://csd.clld.org",
        "license": "CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. Changes: selected entries and languages, comments converted to plain text.",
        "entries": out,
    }
    (ROOT / "woccon_language/csd_catawban.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(out), "entries;", sum("editors_comment" in e for e in out), "with comments;", {v: sum(v in e for e in out) for v in KEEP.values()})


if __name__ == "__main__":
    main()
