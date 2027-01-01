#!/usr/bin/env python3
"""Evidence sheets for suggested Woccon words: why each is the best guess, with a source and page for every step.

    python scripts/word_case.py --check                  # say what is missing, write nothing
    python scripts/word_case.py --out data/review/<name> # index.html, one sheet per word

Words come from woccon_language/suggested_words.json. One uncited step in any word and no page is written.
"""
import argparse
import base64
import html
import io
import json
import re
import sys
import unicodedata as u
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from woccon_reconstruction.evidence import origin  # noqa: E402
from woccon_reconstruction.word_case import (  # noqa: E402
    CHECKED, COMPARED, MATCHED, SAME, SAME_PLUS, asks, build, check, data, plain, rules_used, spelling_record, words)

e = html.escape
CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#11131b);--ink:light-dark(#14161d,#eceef6);--mute:light-dark(#555b6e,#a6adc4);--line:light-dark(#d5d9e6,#343a50);--soft:light-dark(#eef1fd,#1b2033);--blue:light-dark(#1b3fd1,#8ea4ff);--warn:light-dark(#8a4b00,#ffc37a)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}html{scroll-padding-top:16px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Figtree,system-ui,sans-serif;overflow-x:clip}
.w{max-width:960px;margin:auto;padding-inline:max(16px,4vw)}
header{background:#1b3fd1;color:#fff;padding-block:30px 26px}
h1,h2,.f{font-family:"Gentium Plus","Charis SIL",Georgia,serif}
h1{font-size:clamp(30px,6vw,46px);line-height:1.05;margin:0 0 10px}header p{margin:0;max-width:62ch;font-size:17px}
nav{display:flex;flex-wrap:wrap;gap:10px;margin:22px 0 0}nav a{display:flex;align-items:baseline;gap:8px;min-height:44px;padding:7px 14px;border:1px solid var(--line);border-radius:8px;color:inherit;text-decoration:none}nav a:hover{border-color:var(--blue)}nav .f{font-size:20px;color:var(--blue)}
:focus-visible{outline:3px solid var(--blue);outline-offset:2px}
.note{background:var(--soft);border-radius:10px;padding:16px 18px;margin:24px 0 0}.note p{margin:0;max-width:70ch}.note p+p{margin-top:10px}
article{border-top:1px solid var(--line);margin-top:44px;padding-top:30px}
h2{font-size:clamp(38px,8vw,60px);line-height:1.1;margin:0;overflow-wrap:anywhere}
.g{font-size:22px;font-weight:700;margin:0}.k{color:var(--mute);margin:6px 0 0}
.lv{margin:18px 0 0;padding:0;border-top:1px solid var(--line)}.lv div{display:grid;grid-template-columns:minmax(0,220px) 84px minmax(0,1fr);gap:2px 16px;padding:9px 0;border-bottom:1px solid var(--line);align-items:baseline}.lv dt{color:var(--mute)}.lv div:first-child dt{color:inherit;font-weight:700}.lv dd{margin:0}.lv b{color:var(--blue)}.lv .low b{color:var(--warn)}
nav small{font-size:14px;color:var(--mute)}
.sum{font-size:18px;max-width:66ch;margin:16px 0 0}
h3{font-size:18px;margin:30px 0 10px}
.c a{color:var(--blue)}.c{font-size:14px;color:var(--mute);white-space:normal}
.part{font-weight:600;margin:16px 0 0}.part .f{font-size:20px;font-weight:400}
ol,ul{margin:0;padding:0;list-style:none}
.s{display:grid;grid-template-columns:92px 1fr;gap:4px 18px;padding:12px 0;border-top:1px solid var(--line)}
.s>.f{font-size:28px;line-height:1.2}.s p{margin:0;max-width:68ch}.s .o{color:var(--warn);font-weight:600}.s .o .f{font-size:19px;font-weight:400}.s .p{font-size:15px;color:var(--mute)}
.r{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:8px 20px;padding:12px 0;border-top:1px solid var(--line);align-items:center}
.r .f{font-size:21px;overflow-wrap:anywhere}.r p{margin:0}.r img{display:block;max-width:100%;max-height:84px;background:#fff;border:1px solid var(--line);border-radius:6px;padding:6px}
.r:has(.wide){grid-template-columns:1fr}.r .wide{max-height:none}
.li li{padding:9px 0 9px 18px;position:relative;max-width:72ch}.li li::before{content:"";position:absolute;left:2px;top:19px;width:6px;height:6px;border-radius:50%;background:var(--blue)}.ag li::before{background:var(--warn)}
.held a{color:var(--blue);font-weight:600}.held{border-left:4px solid var(--warn);background:var(--soft);padding:14px 16px;margin:18px 0 0;max-width:72ch}details{margin:30px 0 0}summary{cursor:pointer;font-weight:600;min-height:44px;display:flex;align-items:center;color:var(--blue)}
.src{margin-top:52px;background:var(--soft);padding-block:26px 40px}.src h2{font-size:28px}.src li{padding:5px 0;max-width:80ch;overflow-wrap:anywhere}
@media(max-width:640px){.lv div{grid-template-columns:minmax(0,1fr) auto}.lv dd:last-child{grid-column:1/-1}.s{grid-template-columns:64px 1fr;gap:4px 12px}.r{grid-template-columns:1fr}}
"""


def short(cites):
    """'rudes2000:230' -> 'Rudes 2000:230', pages of one source together."""
    got = {}
    for c in cites:
        k, p = c.split(":", 1)
        got.setdefault(k, []).append(p)
    out, links = [], []
    for k, ps in got.items():
        if k == "siebert_cards":
            links += [f'<a href="https://diglib.amphilsoc.org/node/{734460 + int(p)}">Siebert card {p}</a>' for p in ps]
            continue
        if k == "siebert_notes":
            links.append(f'<a href="https://diglib.amphilsoc.org/node/507923">Siebert, Vocabulary Notes, picture {", ".join(ps)}</a>')
            continue
        if k == "siebert_ling_notes":     # n734375_p0015: the item, then the picture in it
            links += [f'<a href="https://diglib.amphilsoc.org/node/{n[1:]}">Siebert, handwritten notes, item {n[1:]}, picture {int(pic)}</a>' for n, pic in (p.split("_p") for p in ps)]
            continue
        if k == "taukchiray_dict":
            links += [f"Taukchiray's dictionary, folder {f}, picture {int(pic)}" for f, pic in (p[:6].split("_") for p in ps)]
            continue
        full = data()["sources"][k]
        m = re.match(r"(.*?\d{4}\]?)[,. ]", full)
        name = m[1] if m else full
        ps = [p for p in ps if p != "list"]
        out.append(name + (":" + ", ".join(ps) if ps and not ps[0].startswith("entry") else " " + ", ".join(ps) if ps else ""))
    return f'<span class="c">[{"; ".join(links + [e(x) for x in out])}]</span>'


def said(x):
    return f'{e(x["text"])} {short(x["cite"])}'


def picture(p, alt):
    f = ROOT / p["image"]
    if not f.exists():
        return '<p class="c">Picture not on this computer.</p>'
    im = Image.open(f).convert("RGB").crop(p["box"])
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=88)
    wide = im.width > 700      # a whole line of print: give it the full row
    show = im.width if wide or im.height <= 64 else round(im.width * 64 / im.height)
    return f'<img{" class=wide" if wide else ""} src="data:image/webp;base64,{base64.b64encode(buf.getvalue()).decode()}" width="{show}" alt="{e(alt)}">'


def sound(slot, tal):
    first, rest = slot.options[0], slot.options[1:]
    why = re.sub(r" \((?:Rudes 2003:)?\d+(?:, \d+)*\)", "", slot.why)
    why = why[0].upper() + why[1:]
    out = f"<p>{e(why)}. {short(slot.cite)}</p>"
    if rest:
        names = " or ".join(f'<span class="f">{e(o)}</span>' if o else "no vowel here" for o in rest)
        out = f'<p class="o">Not settled. Could also be {names}.</p>' + out
    out += "".join(f'<p class="p">{e(x)}.</p>' for x in slot.outside)
    if tal:
        got, note = tal
        bits = []
        for k, ws in got:
            eg = ", ".join(f"{l} ‘{g.split()[-1].lower() if g.endswith(('Dress', 'Pea')) else g}’" for g, l in ws[:3])
            bits.append(f'<span class="f">{e(k)}</span> in {len(ws)} ({e(eg)}{", …" if len(ws) > 3 else ""})')
        line = ("In the recorded words, the same Catawba sound is " + "; ".join(bits) + ". ") if bits else ""
        out += f'<p class="p">{line}{e(note + "." if note else "")}</p>'
    if len(slot.options) > 1 or slot.options[0] != slot.heard[0] if slot.heard else False:
        out += "".join(f'<p class="p">This change is found {e(o)}. {short(c)}</p>' for o, c in origin(slot.rules).items())
    if slot.warn:
        out += f'<p class="p">{e(slot.warn)}. {short(slot.warn_cite)}</p>'
    return f'<li class="s"><span class="f">{e(first)}</span><div>{out}</div></li>'


def sheet(case):
    w = case["word"]
    parts = ""
    for p, ss in case["parts"]:
        made = u.normalize("NFC", "".join(s.options[0] for s, _ in ss))
        origin = {"woccon": "from Lawson's Woccon", "list": "from Lawson's Woccon list" if p.get("lawson") else "from the community word list",
                  "catawba": "worked out from Catawba"}[p["from"]]
        if p["from"] == "catawba" and not case["held"] and plain(made) == plain(p["form"].replace("ʔ", "?")):
            origin += " (comes out the same as Catawba)"
        parts += f'<p class="part"><span class="f">{e(made)}</span> {e(p["meaning"])}, {origin} {short(p["cite"])}</p><ol>'
        if p["from"] == "list":         # a whole word: its name is already in the line above
            parts = parts[:-4] + f'<p class="sum" style="font-size:16px;margin:0">{e(p["why"][0].upper() + p["why"][1:])}.</p>'
            continue
        # settled neighbours with the same reason read as one line
        run = []
        def flush():
            if run:
                s = run[0][0]
                parts_ = "".join(x[0].options[0] for x in run)
                return sound(type(s)([parts_], s.why, "", s.cite), None)
            return ""
        for s, t in ss:
            if p["from"] == "woccon" and s.settled:
                run.append((s, t))
                continue
            parts += flush()
            run = []
            parts += sound(s, t)
        parts += flush() + "</ol>"
    recs = "".join(
        f'<li class="r"><div><p class="f">{e(r["form"])}</p><p>{e(r["gloss"])}</p><p class="c">{e(r.get("language", "Catawba"))}, {e(r["who"])} {short(r["cite"])}; {CHECKED[r["checked"]]}</p></div>'
        + (picture(r["print"], f'{r["form"]} as printed') if r.get("print") else "") + "</li>" for r in w["records"])
    li = lambda xs: "".join(f"<li>{x}</li>" for x in xs)
    SAID = {"used": "Used", "possible": "Possible, not used", "no": "Doesn't apply"}
    rules = li(f"<b>{e(a['says'])}.</b> {SAID[w['rules'][a['id']]['answer']]}. {said(w['rules'][a['id']])}" for a in asks(w))
    said_rule = lambda r: e(r.text) if r.text and not r.id.startswith("section_") else f"Woccon {e(r.woccon)} matches Catawba {e(r.catawba)}" if r.woccon else ""
    texts = list(dict.fromkeys(x for x in map(said_rule, rules_used(w)) if x))
    base = f'<details><summary>The {len(texts)} approved rules checked for this word</summary><ul class="li">{li(texts)}</ul></details>'
    held = (f'<p class="held"><b>Held back: this is the Catawba word.</b> {said(w["same_as_catawba"])}</p>' if case["held"] else "")
    if case["held"] and isinstance(w["same_as_catawba"]["instead"], str):
        other = next(x for x in words() if x["id"] == w["same_as_catawba"]["instead"])
        held = held.replace("</p>", f' <a href="#{e(other["id"])}">See {e(other["gloss"])}</a></p>')
    made = w["kind"] == "newly built"
    how = f'<h3>Why it was built, not worked out</h3><p class="sum" style="font-size:16px;margin:0">{said(w["tried"])}</p><h3>What Woccon itself shows about joining them</h3><p class="sum" style="font-size:16px;margin:0">{said(w["woccon_pattern"])}</p><h3>What stands first</h3><p class="sum" style="font-size:16px;margin:0">{said(w["order"])}</p><h3>Does Catawba agree?</h3><p class="sum" style="font-size:16px;margin:0">{said(w["catawba_pattern"])}</p>' if made else f'<h3>The other way: built from Woccon words</h3><p class="sum" style="font-size:16px;margin:0">{said(w["built_instead"])}</p>' if w.get("built_instead") else ""
    rate = case["rating"]
    row = lambda name, k: (f'<div class="{"" if rate[k][0] == "Medium" else "low"}"><dt>{name}</dt><dd><b>{rate[k][0]}</b></dd>'
                           f'<dd>{e(rate[k][1])}.{" " + short(w["lower"]["cite"]) if k == "overall" and w.get("lower") else ""}</dd></div>')
    return f"""<article id="{e(w['id'])}"><p class="g">{e(w['gloss'])}</p><h2>*{e(case['form'])}</h2>
<p class="k">{"Not suggested. Shown so the reasons can be checked." if case["held"] else f"Suggested word, {e(w['kind'])}. Not recorded, not in the dictionary."}</p>{held}
<dl class="lv">{row("Confidence overall", "overall")}{row("Woccon said it this way" if made else "Woccon used this word", "used")}{row("If so, it's spelled right", "sounds")}</dl>
<p class="sum">{said(w['summary'])}</p>
{how}<h3>{"Where each piece comes from" if made else "Why each sound"}</h3>{parts}
{f"<h3>Other Woccon patterns that could change it</h3><ul class=li>{rules}</ul>" if rules else ""}
<h3>Where it is written down</h3><ul>{recs}</ul>
<h3>Siouan relatives</h3><p class="sum" style="font-size:16px;margin:0">{said(w['siouan'])}</p>
<h3>What supports it</h3><ul class="li">{li(said(x) for x in w['for'])}</ul>
<h3>What counts against it</h3><ul class="li ag">{li(said(x) for x in w['against'])}</ul>
{f"<h3>Also found, and why it isn't used</h3><ul class='li'>{li(said(x) for x in w['considered'])}</ul>" if w.get("considered") else ""}
<h3>What would change it</h3><ul class="li">{li(e(x) for x in w['would_change'])}</ul>
{base}</article>"""


def page(cases):
    used = {c.split(":")[0] for c in re.findall(r'"([a-z0-9_]+:[^"]+)"', json.dumps([c["word"] for c in cases], ensure_ascii=False)) if c.split(":")[0] in data()["sources"]}
    used |= {c.split(":")[0] for k in cases for _, ss in k["parts"] for s, _ in ss for c in s.cite + s.warn_cite}
    nav = "".join(f'<a href="#{e(c["word"]["id"])}">{e(c["word"]["gloss"])} <span class="f">*{e(c["form"])}</span> <small>{"Held back" if c["held"] else c["rating"]["overall"][0]}</small></a>' for c in cases)
    first, inside, tried = spelling_record()
    src = "".join(f"<li>{e(data()['sources'][k])}</li>" for k in sorted(used))
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Woccon word evidence sheets</title>
<meta name="claude:search" content="Evidence sheets for suggested Woccon words. Each sheet shows a proposed word, the reason and source for every sound, printed crops of the records it rests on, what supports it and what counts against it. A cited dossier for people reviewing language reconstruction.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gentium+Plus:ital,wght@0,400;0,700&family=Figtree:wght@400;600;700&display=swap">
<style>{CSS}</style></head><body>
<header><div class="w"><h1>Woccon word evidence sheets</h1><p>Each suggested word, why it is the best guess from what we hold, and where every step comes from.</p></div></header>
<main class="w"><nav aria-label="Words">{nav}</nav>
<div class="note"><p><b>These are suggestions, not recorded words.</b> A sheet shows the best-supported guess. It can't show what Woccon speakers actually said, and the community decides what is taught.</p>
<p><b>What the confidence ratings mean.</b> They answer two questions, and the overall rating is the lower answer. They follow a fixed rule, not a calculated chance. Medium is the highest any of these words can get, because none is recorded whole.</p>
<p><b>Two ways to get a word.</b> First we work back from Catawba and forward through the approved Woccon rules. If that gives nothing, or gives the Catawba word back, we don't offer it. We build the meaning from recorded Woccon words instead, and mark it “newly built”.</p>
<p><b>Did Woccon use this word?</b> Catawba is a weaker guide than it looks. Of {COMPARED} items on Lawson's Woccon list that Rudes could compare, {MATCHED} are related to some Catawba word, but only {len(SAME | SAME_PLUS)} to the Catawba word with the same meaning, a bit more than one in five. A quarter of those are numbers. {short(["rudes2000:238", "rudes2000:241-244"])}</p>
<p><b>Is it spelled right?</b> We ran our rules on {tried} recorded words, comparing stems only. The first spelling was exactly right for {first}, and the right one was among the options we list for {inside}. The rules came partly from these same words, so expect a little worse on new ones.</p>
<p>The counts of recorded words use Rudes's reading of Lawson's spellings, printing errors corrected. That reading leaned partly on Catawba, so the counts run a little kind. A star (*) means worked out, not written down. A dot (·) marks a long vowel and a hook (ą) a nasal one.</p></div>
{"".join(sheet(c) for c in cases)}</main>
<footer class="src"><div class="w"><h2>Sources</h2><ul>{src}</ul></div></footer></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    bad = [f"{w.get('gloss')}: {p}" for w in words() for p in check(w)]
    if bad:
        sys.exit("No page written. Fix these first:\n  " + "\n  ".join(bad))
    cases = [build(w) for w in words()]
    for c in cases:
        print(f"{c['word']['gloss']:10} *{c['form']:12} {c['rating']['overall'][0]:9} used: {c['rating']['used'][0]:9} sounds: {c['rating']['sounds'][0]}")
    if a.out and not a.check:
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "index.html").write_text(page(cases), encoding="utf-8")
        print("wrote", a.out / "index.html")


if __name__ == "__main__":
    main()
