"""Command line: python -m text2sql <command>."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from . import baselines, benchmark, llm_adapter, protocol
from .metrics import accuracy, breakdown, mcnemar_exact


def cmd_build(args):
    items = benchmark.build()
    benchmark.write(items)
    print(f"{len(items)} questions -> {benchmark.BENCH}  fingerprint {benchmark.fingerprint(items)}")


def cmd_score(args):
    df = protocol.score_tuning(args.tag)
    Path("reports").mkdir(exist_ok=True)
    df.to_csv(f"reports/tuning_{args.tag}.csv", index=False)
    k, n, p, lo, hi = accuracy(df)
    print(f"{args.tag} on tuning: {k}/{n} = {100*p:.1f}%  (95% CI {100*lo:.1f} to {100*hi:.1f})")
    print(breakdown(df, "difficulty").to_string(index=False))
    print(df.verdict.value_counts().to_string())
    if args.errors:
        for r in df[df.verdict != "correct"].itertuples():
            print(f"\n[{r.id}] {r.verdict} ({r.family}) {r.question}\n  pred: {r.pred_sql}\n  {r.detail}")


def cmd_export(args):
    if args.split == "frozen":
        rows = protocol.export_frozen(args.tag)
    else:
        rows = llm_adapter.export_blinded("tuning")
    Path(args.out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"{len(rows)} blinded questions -> {args.out}")


def cmd_ingest(args):
    if args.split == "frozen":
        protocol.require_lock(args.tag)
    answers = json.loads(Path(args.answers).read_text())
    llm_adapter.ingest(args.tag, args.split, args.prompt, args.model, answers)
    print(f"ingested {len(answers)} answers for {args.tag}/{args.split}")


def cmd_baseline(args):
    answers = {r["id"]: baselines.trivial_sql(r["question"]) for r in llm_adapter.export_blinded(args.split)}
    meta = {"tag": args.tag, "prompt_sha": "none", "prompt_path": "none", "model": "trivial-baseline", "mode": "script", "replayable_by_script": True}
    llm_adapter.write_preds(args.tag, args.split, answers, meta)
    print(f"baseline answers written for {args.tag}/{args.split}")


def cmd_freeze(args):
    tuning = protocol.score_tuning(args.tag)
    lock = protocol.freeze(args.tag, args.prompt, args.baseline, args.min_accuracy, args.min_ci_lower, tuning)
    print(json.dumps(lock, indent=2))


def cmd_evaluate(args):
    lock, out, passed = protocol.evaluate_frozen(args.tag, args.allow_repeat)
    text = protocol.write_report(lock, out, passed, f"reports/frozen_{args.tag}.md")
    out[args.tag].to_csv(f"reports/frozen_{args.tag}.csv", index=False)
    out[lock["baseline_tag"]].to_csv(f"reports/frozen_{lock['baseline_tag']}.csv", index=False)
    print(text)


def cmd_compare(args):
    a, b = protocol.grade_split(args.a, args.split), protocol.grade_split(args.b, args.split)
    if args.split == "frozen":
        raise SystemExit("Refused: frozen scoring goes through evaluate-frozen only.")
    ao, bo, p = mcnemar_exact(a, b)
    print(f"{args.a} only correct: {ao}, {args.b} only correct: {bo}, exact McNemar p = {p:.3g}")


def cmd_llm_run(args):
    if args.split == "frozen":
        protocol.require_lock(args.tag)
    llm_adapter.run(args.tag, args.split, args.prompt, args.model)
    print("done")


def main(argv=None):
    p = argparse.ArgumentParser(prog="text2sql")
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("build").set_defaults(fn=cmd_build)
    x = s.add_parser("score"); x.add_argument("--tag", required=True); x.add_argument("--errors", action="store_true"); x.set_defaults(fn=cmd_score)
    x = s.add_parser("export"); x.add_argument("--tag", required=True); x.add_argument("--split", choices=["tuning", "frozen"], required=True); x.add_argument("--out", required=True); x.set_defaults(fn=cmd_export)
    x = s.add_parser("ingest"); x.add_argument("--tag", required=True); x.add_argument("--split", choices=["tuning", "frozen"], required=True); x.add_argument("--prompt", required=True); x.add_argument("--model", required=True); x.add_argument("--answers", required=True); x.set_defaults(fn=cmd_ingest)
    x = s.add_parser("baseline"); x.add_argument("--tag", default="baseline_trivial"); x.add_argument("--split", choices=["tuning", "frozen"], required=True); x.set_defaults(fn=cmd_baseline)
    x = s.add_parser("freeze"); x.add_argument("--tag", required=True); x.add_argument("--prompt", required=True); x.add_argument("--baseline", default="baseline_trivial"); x.add_argument("--min-accuracy", type=float, required=True); x.add_argument("--min-ci-lower", type=float, required=True); x.set_defaults(fn=cmd_freeze)
    x = s.add_parser("evaluate-frozen"); x.add_argument("--tag", required=True); x.add_argument("--allow-repeat", action="store_true"); x.set_defaults(fn=cmd_evaluate)
    x = s.add_parser("compare"); x.add_argument("--a", required=True); x.add_argument("--b", required=True); x.add_argument("--split", choices=["tuning", "frozen"], default="tuning"); x.set_defaults(fn=cmd_compare)
    x = s.add_parser("llm-run"); x.add_argument("--tag", required=True); x.add_argument("--split", choices=["tuning", "frozen"], required=True); x.add_argument("--prompt", required=True); x.add_argument("--model", required=True); x.set_defaults(fn=cmd_llm_run)
    a = p.parse_args(argv)
    a.fn(a)
