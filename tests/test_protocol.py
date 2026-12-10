import json

import pytest

from text2sql import benchmark, llm_adapter, protocol


def _answer(tag, split, prompt, sql_for=lambda it: it["gold_sql"]):
    items = [i for i in benchmark.load() if i["split"] == split]
    llm_adapter.ingest(tag, split, prompt, "test-model", {i["id"]: sql_for(i) for i in items})


def _baseline(tag="base"):
    for split in ("tuning", "frozen"):
        _answer(tag, split, "prompts/v1.txt", lambda it: "SELECT 1")


def _freeze(tag="cand"):
    _baseline()
    _answer(tag, "tuning", "prompts/v2.txt")
    return protocol.freeze(tag, "prompts/v2.txt", "base", 0.8, 0.65, protocol.score_tuning(tag))


def test_frozen_export_needs_a_lock(repo):
    with pytest.raises(SystemExit):
        protocol.export_frozen("cand")


def test_ingest_and_evaluate_refuse_without_lock(repo):
    with pytest.raises(SystemExit):
        protocol.evaluate_frozen("cand")


def test_cannot_freeze_twice(repo):
    _freeze()
    with pytest.raises(SystemExit):
        protocol.freeze("cand", "prompts/v2.txt", "base", 0.8, 0.65, protocol.score_tuning("cand"))


def test_frozen_is_scored_once(repo):
    _freeze()
    protocol.export_frozen("cand")
    _answer("cand", "frozen", "prompts/v2.txt")
    lock, out, passed = protocol.evaluate_frozen("cand")
    assert passed
    with pytest.raises(SystemExit):
        protocol.evaluate_frozen("cand")
    protocol.evaluate_frozen("cand", allow_repeat=True)
    events = [json.loads(l) for l in protocol.LOG.read_text().splitlines()]
    assert [e["repeat"] for e in events if e["event"] == "score_frozen"] == [False, True]


def test_prompt_edit_after_lock_is_refused(repo):
    _freeze()
    _answer("cand", "frozen", "prompts/v2.txt")
    (repo / "prompts" / "v2.txt").write_text(open("prompts/v2.txt").read() + "\n- extra rule\n")
    with pytest.raises(SystemExit):
        protocol.evaluate_frozen("cand")


def test_benchmark_change_after_lock_is_refused(repo):
    _freeze()
    _answer("cand", "frozen", "prompts/v2.txt")
    lines = open("data/benchmark.jsonl").read().splitlines()
    open("data/benchmark.jsonl", "w").write("\n".join(lines[:-1]) + "\n")
    with pytest.raises(SystemExit):
        protocol.evaluate_frozen("cand")


def test_failing_the_bar_is_reported(repo):
    _baseline()
    _answer("cand", "tuning", "prompts/v2.txt")
    protocol.freeze("cand", "prompts/v2.txt", "base", 0.8, 0.65, protocol.score_tuning("cand"))
    _answer("cand", "frozen", "prompts/v2.txt", lambda it: "SELECT 1")
    _, _, passed = protocol.evaluate_frozen("cand")
    assert not passed
