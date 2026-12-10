"""Plug a model in: file predictions (in-session or script) or a live API run.

Predictions live in preds/<tag>.csv (id, sql) with preds/<tag>.meta.json next to it.
The meta records how the answers were produced, and is part of what the lock checks."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from . import benchmark, schema

PREDS = Path("preds")
IN_SESSION = {"mode": "in_session", "replayable_by_script": False}


def prompt_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def render_system(prompt_path) -> str:
    return Path(prompt_path).read_text().replace("{schema}", schema.schema_text())


def meta_path(tag):
    return PREDS / f"{tag}.meta.json"


def read_preds(tag) -> dict[str, str]:
    with open(PREDS / f"{tag}.csv", newline="") as fh:
        return {r["id"]: r["sql"] for r in csv.DictReader(fh)}


def write_preds(tag, split, answers: dict[str, str], meta: dict):
    items = [i for i in benchmark.load() if i["split"] == split]
    ids = {i["id"] for i in items}
    if set(answers) != ids:
        missing, extra = sorted(ids - set(answers)), sorted(set(answers) - ids)
        raise SystemExit(f"Answers must cover exactly the {split} ids. Missing {missing[:5]}, extra {extra[:5]}.")
    PREDS.mkdir(exist_ok=True)
    existing = {}
    if (PREDS / f"{tag}.csv").exists():
        existing = {k: v for k, v in read_preds(tag).items() if k not in ids}  # keep the other split
    merged = {**existing, **answers}
    with open(PREDS / f"{tag}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "sql"])
        for k in sorted(merged):
            w.writerow([k, merged[k]])
    old = json.loads(meta_path(tag).read_text()) if meta_path(tag).exists() else {"splits": {}}
    old.update({k: v for k, v in meta.items() if k != "split"})
    old["splits"][split] = {"created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "n": len(answers)}
    meta_path(tag).write_text(json.dumps(old, indent=2, sort_keys=True) + "\n")


def export_blinded(split: str):
    """Only what a model may see: id and question. Never gold SQL, family or difficulty."""
    return [{"id": i["id"], "question": i["question"]} for i in benchmark.load() if i["split"] == split]


def ingest(tag, split, prompt_path, model, answers):
    meta = {"tag": tag, "prompt_sha": prompt_sha(prompt_path), "prompt_path": str(prompt_path), "model": model, **IN_SESSION}
    write_preds(tag, split, answers, meta)


def parse_sql(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, flags=re.S | re.I)
    return (m.group(1) if m else text).strip()


def run(tag, split, prompt_path, model, client=None, max_tokens: int = 600):
    """Live API run. Needs `pip install anthropic` and ANTHROPIC_API_KEY. Not used for the committed results."""
    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    system = render_system(prompt_path)
    answers = {}
    for q in export_blinded(split):
        msg = client.messages.create(model=model, max_tokens=max_tokens, temperature=0, system=system,
                                     messages=[{"role": "user", "content": q["question"]}])
        answers[q["id"]] = parse_sql("".join(b.text for b in msg.content if getattr(b, "type", "") == "text"))
    meta = {"tag": tag, "prompt_sha": prompt_sha(prompt_path), "prompt_path": str(prompt_path), "model": model, "mode": "api", "replayable_by_script": True}
    write_preds(tag, split, answers, meta)
    return answers
