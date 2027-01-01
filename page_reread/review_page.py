"""Side-by-side review pages: the printed word above the ways it could be typed, tap to answer.

Use this whenever a person has to check a transcription against its source. A spec (dict) says what
to ask; build() writes index.html and images.js, to publish as a private artifact with the `db`
capability declared, so answers save as the reviewer goes and Claude can read them back.

  spec = {"title", "search", "heading", "intro", "key",        # key: a new name for each page
          "questions": [{"title", "tip", "refs": [[item_id, caption]], "items": [item, ...]}],
          "scan": {"title", "tip", "groups": [{"key", "title", "items": [item, ...]}]}}
  item = {"id", "image": path, "box": [x0, y0, x1, y1], "page",
          "options": [spelling, ...]  # a question: 2+ spellings of the same length in letters
          or "text": spelling}        # a quick-scan word the readers agree on
  A question about a rule rather than a word shows whole passages beside its possible wordings:
  item = {"id", "title", "why", "prints": [{"image", "box", "cap", "show": width on screen}], "full": [stored text, ...],
          "choices": [{"key", "label", "text"}]}   # {braces} in a text mark what differs

Look at contact_sheet() before publishing: a crop of the wrong word makes the answer useless.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from page_reread.marks import line_bands

TEMPLATE = Path(__file__).with_name("review_page.html")
INK = 140


def segment_words(ink, n):
    """Split a line's ink into n words at its n-1 widest gaps; None if it can't be done."""
    xs = np.flatnonzero(ink.any(0))
    if not len(xs) or n < 1:
        return None
    cuts = np.flatnonzero(np.diff(xs) > 1)
    runs = list(zip([xs[0], *xs[cuts + 1]], [*xs[cuts], xs[-1]]))
    if n > len(runs):
        return None
    gaps = [runs[i + 1][0] - runs[i][1] for i in range(len(runs) - 1)]
    split = set(sorted(range(len(gaps)), key=lambda i: -gaps[i])[: n - 1])
    out, start = [], runs[0][0]
    for i, (_, end) in enumerate(runs):
        if i in split or i == len(runs) - 1:
            out.append((int(start), int(end)))
            start = runs[i + 1][0] if i + 1 < len(runs) else None
    return out


def trim_punctuation(ink, x0, x1, token):
    """Drop a bracket, comma or full stop printed against the word, which reviewers can take for a mark."""
    xs = np.flatnonzero(ink[:, x0:x1 + 1].any(0)) + x0
    cuts = np.flatnonzero(np.diff(xs) > 1)
    runs = list(zip([xs[0], *xs[cuts + 1]], [*xs[cuts], xs[-1]]))
    narrow = lambda r: r[1] - r[0] < 0.4 * ink.shape[0]
    while token and token[0] in "([“" and len(runs) > 1 and narrow(runs[0]):
        token, runs = token[1:], runs[1:]
    while token and token[-1] in ")].,;:!”" and len(runs) > 1 and narrow(runs[-1]):
        token, runs = token[:-1], runs[:-1]
    return int(runs[0][0]), int(runs[-1][1])


def find_word(image, line_text, word, line, n_lines):
    """(box, sure) for `word` in a strip image, from the transcription of its line. sure=False means
    the strip's lines or words didn't pair up with the text, so the box is a guess to check by eye."""
    ink = np.array(Image.open(image).convert("L")) < INK
    bands = line_bands(ink)
    if not bands:
        return None, False
    sure = len(bands) == n_lines
    y0, y1 = bands[line if sure else min(len(bands) - 1, round(line * len(bands) / n_lines))]
    toks = re.sub(r"\[(cut|\?)\]|\|", " ", line_text).split()
    strip = lambda t: t.strip(".,;:!()[]“”\"")
    i = next((i for i, t in enumerate(toks) if strip(t) == strip(word)), None)
    words = segment_words(ink[y0:y1], len(toks))
    if i is None or words is None:
        return None, False
    x0, x1 = trim_punctuation(ink[y0:y1], *words[i], toks[i])
    return [x0, int(y0), x1, int(y1)], sure


def letters(s):
    """Letters with their marks attached, so 'ā́' counts as one."""
    out = []
    for c in unicodedata.normalize("NFD", s):
        if unicodedata.combining(c) and out:
            out[-1] += c
        else:
            out.append(c)
    return [unicodedata.normalize("NFC", c) for c in out]


def option_runs(options):
    """Each option as [[letter, differs], ...], flagging the letters where the options differ."""
    cs = [letters(o) for o in options]
    if len({len(c) for c in cs}) != 1:
        return [[[ch, 0] for ch in c] for c in cs]  # different lengths: show without highlighting
    diff = [len({c[i] for c in cs}) > 1 for i in range(len(cs[0]))]
    return [[[ch, int(d)] for ch, d in zip(c, diff)] for c in cs]


def shuffled(id_, options):
    """A fixed order that doesn't follow the reader order, so position gives nothing away."""
    return sorted(options, key=lambda o: hashlib.sha256(f"{id_}|{o}".encode()).hexdigest())


def _uri(im, fmt):
    buf = io.BytesIO()
    im.save(buf, fmt, **({"quality": 80} if fmt == "JPEG" else {"optimize": True}))
    return base64.b64encode(buf.getvalue()).decode()


def rule_card(it, images):
    """A question about a rule: the page needs its passages, stored text and possible wordings."""
    keys = [c["key"] for c in it["choices"]]
    if len(set(keys)) != len(keys) or "none" in keys:
        raise ValueError(f"choice keys must be unique and not 'none': {it['id']}")
    by = {c["key"]: c for c in it["choices"]}
    order = shuffled(it["id"], keys)
    prints = []
    for n, p in enumerate(it["prints"]):
        crop = Image.open(p["image"]).convert("RGB" if p.get("colour") else "L").crop(p["box"])   # colour: coloured ink is the question
        crop.thumbnail((1100, 1600))
        name = f"{it['id']}_{n}.png"
        images[name] = _uri(crop if p.get("colour") else crop.quantize(16), "PNG")   # a small palette turns red ink brown
        prints.append([name, crop.width, crop.height, p["cap"], p.get("show", crop.width)])
    runs = lambda s: [[part, i % 2] for i, part in enumerate(re.split(r"[{}]", s)) if part]
    return {"r": 1, "title": it["title"], "why": it["why"], "pr": prints, "full": it.get("full", []),
            "t": order, "o": [[by[k]["label"], runs(by[k]["text"])] for k in order]}


def all_items(spec):
    for q in spec["questions"]:
        yield from q["items"]
    for g in (spec.get("scan") or {}).get("groups", []):
        yield from g["items"]


def build(spec, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    items, images = {}, {}
    for it in all_items(spec):
        if it["id"] in items:
            raise ValueError(f"duplicate id {it['id']}")
        if it.get("choices"):
            items[it["id"]] = rule_card(it, images)
            continue
        im = Image.open(it["image"]).convert("RGB")
        x0, y0, x1, y1 = it["box"]
        crop = im.crop((max(0, x0 - 5), max(0, y0 - 12), min(im.width, x1 + 6), min(im.height, y1 + 12)))
        images[it["id"] + ".png"] = _uri(crop, "PNG")
        d = {"w": crop.width, "h": crop.height, "p": it.get("page"),
             "bg": "#%02x%02x%02x" % tuple(int(v) for v in np.percentile(np.array(crop).reshape(-1, 3), 80, axis=0))}
        if it.get("options"):
            opts = shuffled(it["id"], it["options"])
            half = max(480, (x1 - x0) // 2 + 40)
            left = max(0, min((x0 + x1) // 2 - half, im.width - 2 * half))
            top = max(0, y0 - 70)
            ctx = im.crop((left, top, min(im.width, left + 2 * half), min(im.height, y1 + 70)))
            ImageDraw.Draw(ctx).rectangle((x0 - left - 10, y0 - top - 8, x1 - left + 10, y1 - top + 8),
                                          outline=(27, 63, 209), width=5)
            ctx.thumbnail((1100, 400))
            images[it["id"] + "_line.jpg"] = _uri(ctx, "JPEG")
            runs = [[[o, 0]] for o in opts] if it.get("plain") else option_runs(opts)  # plain: English, nothing to highlight
            d.update(o=runs, t=opts, lw=ctx.width, lh=ctx.height)
        else:
            d["t"] = [it["text"]]
        items[it["id"]] = d
    ids = lambda xs: [x["id"] for x in xs]
    page = {k: spec[k] for k in ("title", "heading", "intro", "key")}
    page["questions"] = [{**q, "items": ids(q["items"])} for q in spec["questions"]]
    page["scan"] = {**spec["scan"], "groups": [{**g, "items": ids(g["items"])} for g in spec["scan"]["groups"]]} \
        if spec.get("scan") else None
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
    js = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = TEMPLATE.read_text(encoding="utf-8")
    for tag, val in (("__TITLE__", esc(spec["title"])), ("__SEARCH__", esc(spec["search"])),
                     ("__ITEMS__", js(items)), ("__PAGE__", js(page))):
        html = html.replace(tag, val)
    (out / "index.html").write_text(html, encoding="utf-8")
    (out / "images.js").write_text("window.IMG={\n" + ",\n".join(f'"{k}":"{v}"' for k, v in images.items()) + "\n};\n")
    (out / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    return items


def contact_sheet(spec, out, columns=3):
    """Every crop with its spelling, to check by eye that each box is on the right word."""
    from scripts.double_read_report import label_font

    font, tiles = label_font(22), []
    for it in all_items(spec):
        im = Image.open(it["image"]).convert("RGB")
        x0, y0, x1, y1 = it["box"]
        ImageDraw.Draw(im).rectangle((x0 - 5, y0 - 5, x1 + 5, y1 + 5), outline=(230, 0, 0), width=3)
        c = im.crop((max(0, x0 - 60), max(0, y0 - 14), min(im.width, x1 + 60), min(im.height, y1 + 14)))
        c.thumbnail((640, 90))
        t = Image.new("RGB", (680, 130), "white")
        t.paste(c, (10, 34))
        ImageDraw.Draw(t).text((10, 4), f"{it['id']}  {' | '.join(it.get('options') or [it['text']])}", font=font, fill=(0, 0, 160))
        tiles.append(t)
    sheet = Image.new("RGB", (680 * columns, 130 * -(-len(tiles) // columns)), "white")
    for i, t in enumerate(tiles):
        sheet.paste(t, (680 * (i % columns), 130 * (i // columns)))
    sheet.save(out)


def read_answers(spec, rows):
    """{id: {"printed", "status", "note"}} from the page's saved rows ({"id", "data"}).
    For a rule question, "printed" is the key of the choice.
    status: chosen | confirmed | wrong | unsure | open. printed is None unless chosen or confirmed."""
    a = {r["id"]: r["data"] for r in rows}
    out = {}
    for q in spec["questions"]:
        for it in q["items"]:
            d = a.get(it["id"], {})
            st = "chosen" if d.get("form") else "unsure" if d.get("pick") == "none" else "open"
            out[it["id"]] = {"printed": d.get("form"), "status": st, "note": d.get("note", "")}
    for g in (spec.get("scan") or {}).get("groups", []):
        seen = a.get("all-" + g["key"], {}).get("seen")
        for it in g["items"]:
            d = a.get(it["id"], {})
            st = "wrong" if d.get("wrong") else "confirmed" if seen else "open"
            out[it["id"]] = {"printed": it["text"] if st == "confirmed" else None, "status": st, "note": d.get("note", "")}
    return out
