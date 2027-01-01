"""Which dialect a Catawba word belongs to, for the Dictionary's Catawba and Saraw tabs.

Rule from review (Dec 30, 2026): Catawba means Esaw unless a word is marked Saraw. So a word with no mark has dialect None and stays in
the Catawba tab. What counts as a mark, strongest first:

  esaw / saraw    the form is one that Siebert or Rudes sets against the other dialect (woccon_language/dialect_pairs.json)
                  or its own source names its dialect. Where Siebert and a source disagree, Siebert's pair is followed
  saraw_speaker   told to Speck by Margaret or Sally Brown, who spoke mostly Saraw (woccon_language/speck1934_speakers.json).
                  They used Esaw forms too, so this is a likelihood and the panel says so.
"""
from __future__ import annotations

import bisect
import functools
import json
import re
import unicodedata
from pathlib import Path

LANG = Path(__file__).resolve().parents[2] / "woccon_language"
SARAW = ("saraw", "saraw_speaker")
SMALL = set("a an the of to in on at or and is it i you he she we my your his her their be have might".split())


def fold(form: str) -> str:
    """The letters alone: length, stress, hooks and glottal stops are written differently by each recorder."""
    s = unicodedata.normalize("NFD", (form or "").lower()).replace("c\u030c", "tc").replace("s\u030c", "c").replace("ı", "i").replace("ᴀ", "a").replace("ɑ", "a")
    return "".join(c for c in s if "a" <= c <= "z" or c in "əɛɔ")


def words(gloss: str) -> set[str]:
    return set(re.findall(r"[a-z]+", (gloss or "").lower())) - SMALL


@functools.lru_cache(maxsize=1)
def _pairs():
    out = []
    for p in json.loads((LANG / "dialect_pairs.json").read_text(encoding="utf-8"))["pairs"]:
        label = p.get("labels") or ""
        esaw, saraw = fold(p["esaw"]), fold(p["saraw"])
        # Left out: pairs the scholars contradict each other on, ones a speaker used both of, and ones that differ only in marks.
        if "conflict" in label or "both" in label or esaw == saraw or p["gloss"] == "drum":  # 'drum' is built on 'pot', which is in conflict
            continue
        out.append((words(p["gloss"]), {"esaw": esaw, "saraw": saraw}, p["gloss"]))
    return out


@functools.lru_cache(maxsize=1)
def _speck():
    d = json.loads((LANG / "speck1934_speakers.json").read_text(encoding="utf-8"))
    return [(t["page"], t["y"]) for t in d["texts"]], d["texts"], d["speakers"]


def speck_text(location: dict | None) -> dict | None:
    """The numbered text of Speck 1934 a word was read from."""
    if not location or not location.get("page"):
        return None
    starts, texts, _ = _speck()
    y = location["word"][1] if location.get("word") else (location.get("y0", 0) + location.get("y1", 0)) / 2
    i = bisect.bisect_right(starts, (location["page"], y))
    return texts[i - 1] if i else None


@functools.lru_cache(maxsize=1)
def _disputed() -> tuple:
    pairs = json.loads((LANG / "dialect_pairs.json").read_text(encoding="utf-8"))["pairs"]
    return tuple((words(p["gloss"]), {fold(p["esaw"]), fold(p["saraw"])}) for p in pairs if "conflict" in (p.get("labels") or "") or p["gloss"] == "drum")


def named_by_source(catawba: str, note: str = "", excerpt: str = "") -> str | None:
    """The dialect its own source gives: 'Saraw; Rudes 2003a:220', or 'yamá:a? in Saraw' in the quoted line."""
    m = re.match(r"(Esaw|Saraw)\b(?! self-name)", note or "") or re.search(re.escape(catawba) + r" in (Esaw|Saraw)\b", excerpt or "")
    return m.group(1).lower() if m else None


def classify(catawba: str, english: str, source: str = "", location: dict | None = None, note: str = "", excerpt: str = "") -> tuple[str | None, str | None]:
    """(dialect, why), or (None, None) for a word nothing marks. note: the staging file's dialect_or_recorder."""
    form, gloss = fold(catawba), words(english)
    for means, forms, name in _pairs():
        if means & gloss:
            for dialect in ("saraw", "esaw"):
                if form == forms[dialect]:
                    return dialect, f"The {dialect.capitalize()} form of ‘{name}’, set against the {'Esaw' if dialect == 'saraw' else 'Saraw'} one by Siebert or Rudes."
    named = named_by_source(catawba, note, excerpt)
    if named:
        split = any((means & gloss or not means) and form in forms for means, forms in _disputed())
        return named, f"Its source gives it as {named.capitalize()}." + (" Scholars disagree about this word." if split else "")
    if re.search(r"CatawbaTexts-1934|Speck 1934, Catawba Texts", source):  # the file name, and the title the live library gives it
        t = speck_text(location)
        who = _speck()[2].get(t["speaker"]) if t else None
        if who and who["dialect"] == "saraw":
            return "saraw_speaker", f"Told to Speck by {who['name']}, who spoke mostly Saraw but used Esaw words too (text {t['text']})."
    return None, None
