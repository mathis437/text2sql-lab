"""Tuning / frozen protocol for a text-to-SQL prompt.

- Tuning questions can be scored as often as you like.
- `freeze` writes the lock: prompt hash, benchmark fingerprint, comparison-rule hash and
  the pass bar, all fixed before the frozen questions are answered.
- Frozen questions are exported (blind) only after a lock exists, and scored exactly once."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd

from . import benchmark, compare, llm_adapter, sqlexec
from .metrics import accuracy, breakdown

FROZEN = Path("frozen")
LOG = FROZEN / "access_log.jsonl"


def lock_path(tag) -> Path:
    return FROZEN / f"lock_{tag}.json"


def compare_hash() -> str:
    return hashlib.sha256(Path(compare.__file__).read_bytes()).hexdigest()[:16]


def _log(event: dict):
    FROZEN.mkdir(exist_ok=True)
    with LOG.open("a") as fh:
        fh.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **event}) + "\n")


def _events(tag, event):
    if not LOG.exists():
        return []
    return [e for e in map(json.loads, LOG.read_text().splitlines()) if e["tag"] == tag and e["event"] == event]


def grade_split(tag: str, split: str) -> pd.DataFrame:
    items = [i for i in benchmark.load() if i["split"] == split]
    preds = llm_adapter.read_preds(tag)
    conn = sqlexec.connect()
    rows = []
    for it in items:
        pred = preds.get(it["id"])
        verdict, detail = compare.grade(it["gold_sql"], pred, it["ordered"], conn)
        rows.append((it["id"], it["family"], it["difficulty"], it["question"], verdict, detail, pred))
    conn.close()
    return pd.DataFrame(rows, columns=["id", "family", "difficulty", "question", "verdict", "detail", "pred_sql"])


def score_tuning(tag: str) -> pd.DataFrame:
    return grade_split(tag, "tuning")


def require_lock(tag):
    if not lock_path(tag).exists():
        raise SystemExit(f"Refused: no lock for '{tag}'. Freeze the prompt on the tuning set first.")
    return json.loads(lock_path(tag).read_text())


def export_frozen(tag: str):
    lock = require_lock(tag)
    _log({"tag": tag, "event": "export_frozen", "prompt_sha": lock["prompt_sha"]})
    return llm_adapter.export_blinded("frozen")


def freeze(tag, prompt_path, baseline_tag, min_accuracy, min_ci_lower, tuning_df):
    if lock_path(tag).exists():
        raise SystemExit("Refused: this tag is already frozen. Use a new tag for a new experiment.")
    items = benchmark.load()
    k, n, p, lo, hi = accuracy(tuning_df)
    lock = {
        "tag": tag,
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "prompt_path": str(prompt_path),
        "prompt_sha": llm_adapter.prompt_sha(prompt_path),
        "baseline_tag": baseline_tag,
        "benchmark_fingerprint": benchmark.fingerprint(items),
        "tuning_ids": benchmark.ids_fingerprint([i for i in items if i["split"] == "tuning"]),
        "frozen_ids": benchmark.ids_fingerprint([i for i in items if i["split"] == "frozen"]),
        "comparison_rules_hash": compare_hash(),
        "criterion": {"min_accuracy": min_accuracy, "min_wilson_lower_bound": min_ci_lower},
        "tuning_accuracy_at_freeze": {"correct": k, "n": n, "accuracy": round(p, 4)},
    }
    FROZEN.mkdir(exist_ok=True)
    lock_path(tag).write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    return lock


def _check_lock(lock, tag):
    items = benchmark.load()
    if lock["benchmark_fingerprint"] != benchmark.fingerprint(items):
        raise SystemExit("Refused: the benchmark changed since the lock.")
    if lock["comparison_rules_hash"] != compare_hash():
        raise SystemExit("Refused: compare.py changed since the lock.")
    if tag == lock["tag"] and lock["prompt_sha"] != llm_adapter.prompt_sha(lock["prompt_path"]):
        raise SystemExit("Refused: the prompt file changed since the lock.")
    meta = json.loads(llm_adapter.meta_path(tag).read_text())
    if tag == lock["tag"] and meta.get("prompt_sha") != lock["prompt_sha"]:
        raise SystemExit("Refused: the predictions were not produced with the locked prompt.")
    if "frozen" not in meta.get("splits", {}):
        raise SystemExit("Refused: no frozen predictions ingested for this tag.")


def evaluate_frozen(tag: str, allow_repeat: bool = False):
    lock = require_lock(tag)
    _check_lock(lock, tag)
    repeat = bool(_events(tag, "score_frozen"))
    if repeat and not allow_repeat:
        raise SystemExit("Refused: already scored once. A second look turns the frozen set into a tuning set. Use --allow-repeat to log a repeat.")
    out = {}
    for t in [tag, lock["baseline_tag"]]:
        df = grade_split(t, "frozen")
        out[t] = df
    cand = out[tag]
    k, n, p, lo, hi = accuracy(cand)
    crit = lock["criterion"]
    passed = bool(p >= crit["min_accuracy"] and lo >= crit["min_wilson_lower_bound"])
    _log({"tag": tag, "event": "score_frozen", "repeat": repeat, "passed": passed})
    return lock, out, passed


def write_report(lock, out, passed, path):
    from .metrics import mcnemar_exact

    tag, base = lock["tag"], lock["baseline_tag"]
    cand, b = out[tag], out[base]
    k, n, p, lo, hi = accuracy(cand)
    bk, bn, bp, blo, bhi = accuracy(b)
    a_only, b_only, pv = mcnemar_exact(cand, b)
    lines = [f"# Frozen-set report: {tag}", "",
             f"Prompt `{lock['prompt_path']}` (sha {lock['prompt_sha']}). Pass bar: accuracy >= {100*lock['criterion']['min_accuracy']:.0f}% and Wilson 95% lower bound >= {100*lock['criterion']['min_wilson_lower_bound']:.0f}%.", "",
             "| system | correct | n | accuracy | 95% CI |", "|---|---|---|---|---|",
             f"| {tag} | {k} | {n} | {100*p:.1f}% | {100*lo:.1f} to {100*hi:.1f} |",
             f"| {base} (baseline) | {bk} | {bn} | {100*bp:.1f}% | {100*blo:.1f} to {100*bhi:.1f} |", "",
             f"Paired exact McNemar vs baseline: {tag} only correct {a_only}, baseline only correct {b_only}, p = {pv:.2g}.", "",
             "## By difficulty", "", breakdown(cand, "difficulty").to_markdown(index=False), "",
             "## Verdicts", "", cand.verdict.value_counts().rename_axis("verdict").reset_index(name="n").to_markdown(index=False), "",
             f"**Verdict: {'PASSED' if passed else 'NOT PASSED'}**"]
    Path(path).write_text("\n".join(lines) + "\n")
    return "\n".join(lines)
