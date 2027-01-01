#!/usr/bin/env python3
"""Train and grade a local page reader on the lines from scripts/export_training_lines.py (docs/LOCAL_READER_PLAN.md, Phase 2).

Runs on UIC's graphics card. Needs torch, torchvision, transformers, peft, accelerate, pillow.

    python scripts/train_page_reader.py grade --name before                     # the model as it comes
    python scripts/train_page_reader.py train --name run1 --limit 32 --epochs 1 # a few minutes: does it run and fit?
    python scripts/train_page_reader.py train --name run1                       # adapter saved each epoch; same command resumes
    python scripts/train_page_reader.py grade --name after --adapter data/training/runs/run1/adapter
    python scripts/train_page_reader.py score data/training/grades/after.jsonl  # no GPU

Settings are chosen on the check lines (a few pages taken out of training), with `grade --split check`. The test pages are for
the before and after grades only: picking settings by them would spoil them.
"""
import argparse
import collections
import json
import math
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from page_reread.notation import load_sheet  # noqa: E402

LINES = ROOT / "data/training/lines"
RUNS = ROOT / "data/training/runs"
GRADES = ROOT / "data/training/grades"
MODEL = "Qwen/Qwen2.5-VL-7B-Instruct"
CHECK_SHARE = 0.06
# Raised letters, hooks, dots, accents: any character plain English print doesn't have.
PLAIN = set("‘’“”–—|°§£½¼")


def load_lines(split):
    rows = []
    for d in sorted(p for p in LINES.iterdir() if p.is_dir()):
        f = d / ("test.jsonl" if split == "test" else "train.jsonl")
        mine = [{**json.loads(l), "path": str(d / json.loads(l)["image"])} for l in f.read_text(encoding="utf-8").splitlines()]
        if split != "test":
            # Whole pages again, so a check line never shares a page with a training line.
            pages = sorted({(r["run"], r["page"]) for r in mine})
            random.Random(d.name).shuffle(pages)
            held, n = set(), 0
            for p in pages:
                if n >= CHECK_SHARE * len(mine):
                    break
                held.add(p)
                n += sum((r["run"], r["page"]) == p for r in mine)
            mine = [r for r in mine if ((r["run"], r["page"]) in held) == (split == "check")]
        rows += mine
    return rows


def prompt(source):
    sheet = load_sheet(source)
    return ("Copy this printed line exactly as it is printed, keeping every accent, hook, dot and raised mark. Do not correct, "
            "translate or explain. If the line has separate columns, put || between them. How to write the marks:\n" + sheet.mark_table())


# --- grading (no GPU) ---------------------------------------------------------------------------

def tidy(source, s):
    """Spacing and quote style don't count; every letter and phonetic mark does."""
    s = load_sheet(source).clean(s)
    s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'").replace("—", "-").replace("–", "-")
    s = re.sub(r"\s*\|\|\s*", " ", s)
    s = re.sub(r"\s+([;:,.)!?])", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def marked_words(s):
    words = [w.strip(".,;:()[]\"!?") for w in s.split()]
    return collections.Counter(w for w in words if any(ord(c) > 127 and c not in PLAIN for c in w))


def score(rows):
    by = collections.defaultdict(collections.Counter)
    for r in rows:
        a, b = tidy(r["source"], r["text"]), tidy(r["source"], r["read"])
        want, got = marked_words(a), marked_words(b)
        x, y = unicodedata.normalize("NFD", a), unicodedata.normalize("NFD", b)
        for k in (r["source"], "all"):
            c = by[k]
            c["lines"] += 1
            c["exact"] += a == b
            c["chars"] += len(x)
            c["wrong"] += distance(x, y)
            c["marked"] += sum(want.values())
            c["marked_right"] += sum((want & got).values())
            c["marked_written"] += sum(got.values())
            c["hooks"] += x.count("\u0328")
            c["hooks_right"] += min(x.count("\u0328"), y.count("\u0328"))
    return by


def show(rows):
    pct = lambda a, b: f"{a}/{b} ({a / b:.0%})" if b else "-"
    print(f"{'source':14}{'whole line right':>20}{'letters wrong':>15}{'marked words right':>22}{'of those it wrote':>20}{'nasal hooks':>16}")
    for k, c in sorted(score(rows).items(), key=lambda t: (t[0] == "all", t[0])):
        print(f"{k:14}{pct(c['exact'], c['lines']):>20}{c['wrong'] / max(1, c['chars']):>15.1%}{pct(c['marked_right'], c['marked']):>22}"
              f"{pct(c['marked_right'], c['marked_written']):>20}{pct(c['hooks_right'], c['hooks']):>16}")


# --- model --------------------------------------------------------------------------------------

def load_model(name, adapter=None):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    # 28 x 28 pixels make one image token: a full line is about 370 tokens, never shrunk below its own pixels.
    proc = AutoProcessor.from_pretrained(name, min_pixels=64 * 28 * 28, max_pixels=640 * 28 * 28)
    proc.tokenizer.padding_side = "left"
    model = AutoModelForImageTextToText.from_pretrained(name, dtype=torch.bfloat16, device_map={"": 0} if torch.cuda.is_available() else None)
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter)
    return model, proc


def batch(proc, rows, answers):
    from PIL import Image
    texts, images = [], []
    for r in rows:
        msg = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt(r["source"])}]}]
        texts.append(proc.apply_chat_template(msg, tokenize=False, add_generation_prompt=True))
        images.append(Image.open(r["path"]).convert("RGB"))
    if not answers:
        return proc(text=texts, images=images, padding=True, return_tensors="pt")
    end = proc.tokenizer.eos_token
    full = proc(text=[t + r["text"] + end for t, r in zip(texts, rows)], images=images, padding=True, return_tensors="pt")
    # Left-padded, so the answer is the last tokens of each row; only those are learned.
    labels = full["input_ids"].clone()
    for i, r in enumerate(rows):
        n = len(proc.tokenizer(r["text"] + end, add_special_tokens=False)["input_ids"])
        labels[i, :-n] = -100
    full["labels"] = labels
    return full


def grade(a):
    import torch
    rows = load_lines(a.split)
    if a.limit:
        rows = random.Random(1).sample(rows, min(a.limit, len(rows)))
    GRADES.mkdir(parents=True, exist_ok=True)
    out = GRADES / f"{a.name}.jsonl"
    if out.exists():
        raise SystemExit(f"{out} is already there; use another --name")
    model, proc = load_model(a.model, a.adapter)
    model.eval()
    rows.sort(key=lambda r: len(r["text"]))
    t0, done = time.time(), []
    for i in range(0, len(rows), a.batch):
        part = rows[i:i + a.batch]
        x = batch(proc, part, False).to(model.device)
        with torch.no_grad():
            y = model.generate(**x, max_new_tokens=160, do_sample=False)
        for r, t in zip(part, proc.batch_decode(y[:, x["input_ids"].shape[1]:], skip_special_tokens=True)):
            done.append({k: r[k] for k in ("source", "run", "page", "strip", "line", "text")} | {"read": t.strip()})
        print(f"\r{len(done)}/{len(rows)}  {time.time() - t0:.0f} s", end="", flush=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in done) + "\n", encoding="utf-8")
    print(f"\n{a.model}  adapter: {a.adapter}  split: {a.split}  ->  {out}")
    show(done)


def train(a):
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    out = RUNS / a.name
    state_file = out / "state.json"
    settings = {k: getattr(a, k) for k in ("model", "epochs", "batch", "accumulate", "lr", "rank", "limit")}
    state = json.loads(state_file.read_text()) if state_file.exists() else {"settings": settings, "epochs_done": 0, "log": []}
    if state["settings"] != settings:
        raise SystemExit(f"{out} was started with other settings ({state['settings']}); use another --name")
    rows, check = load_lines("train"), load_lines("check")
    if a.limit:
        rows, check = random.Random(1).sample(rows, min(a.limit, len(rows))), check[:16]
    print(f"{len(rows)} lines to train on, {len(check)} to check on")
    out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(0)
    model, proc = load_model(a.model)
    if state["epochs_done"]:
        model = PeftModel.from_pretrained(model, out / "adapter", is_trainable=True)
    else:
        # The language half and the vision half both learn: small marks are lost in the vision half first.
        names = [n for n, m in model.named_modules() if isinstance(m, torch.nn.Linear) and "lm_head" not in n and "merger" not in n]
        model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, target_modules=names))
    for p in model.parameters():
        if p.requires_grad:
            p.data = p.data.float()
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model.print_trainable_parameters()
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.01)
    per_epoch = math.ceil(math.ceil(len(rows) / a.batch) / a.accumulate)
    total = per_epoch * a.epochs
    warm = max(1, total // 20)
    step = state["epochs_done"] * per_epoch      # the optimizer's own memory starts afresh on resume; the schedule doesn't
    device = next(model.parameters()).device
    half = torch.autocast(device.type, dtype=torch.bfloat16)

    def check_loss():
        model.eval()
        with torch.no_grad(), half:
            v = [float(model(**batch(proc, check[i:i + a.batch], True).to(device)).loss) for i in range(0, len(check), a.batch)]
        model.train()
        return sum(v) / len(v)

    if not state["log"]:
        state["log"].append({"epoch": 0, "check_loss": check_loss()})
        print(state["log"][-1])
    for epoch in range(state["epochs_done"], a.epochs):
        order = rows[:]
        random.Random(epoch).shuffle(order)
        t0, seen = time.time(), []
        parts = [order[i:i + a.batch] for i in range(0, len(order), a.batch)]
        for i, part in enumerate(parts):
            with half:
                loss = model(**batch(proc, part, True).to(device)).loss
            if not torch.isfinite(loss):
                raise SystemExit("the loss is no longer a number; stopping (try a lower --lr)")
            (loss / a.accumulate).backward()
            seen.append(float(loss.detach()))
            if (i + 1) % a.accumulate == 0 or i + 1 == len(parts):
                rate = min(1, (step + 1) / warm) * 0.5 * (1 + math.cos(math.pi * step / total))
                for g in opt.param_groups:
                    g["lr"] = a.lr * rate
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                opt.zero_grad(set_to_none=True)
                step += 1
                if step % 10 == 0:
                    print(f"epoch {epoch + 1} step {step}/{total} loss {sum(seen[-40:]) / len(seen[-40:]):.4f} {time.time() - t0:.0f} s", flush=True)
        model.save_pretrained(out / "adapter")
        model.save_pretrained(out / f"adapter_epoch{epoch + 1}")
        gb = torch.cuda.max_memory_allocated() / 2**30 if torch.cuda.is_available() else None
        state["log"].append({"epoch": epoch + 1, "train_loss": sum(seen) / len(seen), "check_loss": check_loss(), "seconds": round(time.time() - t0),
                             "peak_gb": gb and round(gb, 1)})
        state["epochs_done"] = epoch + 1
        state_file.write_text(json.dumps(state, indent=1))
        print(state["log"][-1], flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    g, t, s = sub.add_parser("grade"), sub.add_parser("train"), sub.add_parser("score")
    for p in (g, t):
        p.add_argument("--name", required=True)
        p.add_argument("--model", default=MODEL)
        p.add_argument("--limit", type=int, help="only this many lines, to try things out")
    g.add_argument("--adapter")
    g.add_argument("--split", choices=("test", "check"), default="test")
    g.add_argument("--batch", type=int, default=8)
    t.add_argument("--epochs", type=int, default=4)
    t.add_argument("--batch", type=int, default=2)
    t.add_argument("--accumulate", type=int, default=4)
    t.add_argument("--lr", type=float, default=1e-4)
    t.add_argument("--rank", type=int, default=16)
    s.add_argument("file")
    a = ap.parse_args()
    if a.do == "score":
        show([json.loads(l) for l in Path(a.file).read_text(encoding="utf-8").splitlines()])
    else:
        {"grade": grade, "train": train}[a.do](a)


if __name__ == "__main__":
    main()
