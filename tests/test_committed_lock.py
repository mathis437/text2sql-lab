"""The committed lock must still match the committed prompt, benchmark and comparison rules."""
import json
from pathlib import Path

from text2sql import benchmark, llm_adapter, protocol

ROOT = Path(__file__).resolve().parents[1]


def test_committed_lock_is_consistent(monkeypatch):
    monkeypatch.chdir(ROOT)
    lock = json.loads((ROOT / "frozen" / "lock_v2.json").read_text())
    assert lock["prompt_sha"] == llm_adapter.prompt_sha(ROOT / lock["prompt_path"])
    assert lock["benchmark_fingerprint"] == benchmark.fingerprint(benchmark.load())
    assert lock["comparison_rules_hash"] == protocol.compare_hash()


def test_frozen_was_scored_exactly_once(monkeypatch):
    monkeypatch.chdir(ROOT)
    events = [json.loads(l) for l in (ROOT / "frozen" / "access_log.jsonl").read_text().splitlines()]
    assert sum(e["event"] == "score_frozen" for e in events) == 1
    assert not any(e.get("repeat") for e in events)
