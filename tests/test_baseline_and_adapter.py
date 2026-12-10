import json

import pytest

from text2sql import baselines, llm_adapter, protocol, benchmark


def test_trivial_baseline_picks_first_table():
    assert baselines.trivial_sql("How many customers are from France?") == "SELECT COUNT(*) FROM Customer"
    assert baselines.trivial_sql("hello") == "SELECT 1"


def test_blinded_export_has_only_id_and_question(repo):
    rows = llm_adapter.export_blinded("tuning")
    assert rows and all(set(r) == {"id", "question"} for r in rows)
    dumped = json.dumps(rows)
    assert "gold" not in dumped and "SELECT" not in dumped


def test_ingest_requires_exact_id_coverage(repo):
    ids = [r["id"] for r in llm_adapter.export_blinded("tuning")]
    with pytest.raises(SystemExit):
        llm_adapter.ingest("t", "tuning", "prompts/v1.txt", "m", {i: "SELECT 1" for i in ids[:-1]})
    with pytest.raises(SystemExit):
        llm_adapter.ingest("t", "tuning", "prompts/v1.txt", "m", {**{i: "SELECT 1" for i in ids}, "Q999": "SELECT 1"})
    llm_adapter.ingest("t", "tuning", "prompts/v1.txt", "m", {i: "SELECT 1" for i in ids})
    meta = json.loads(llm_adapter.meta_path("t").read_text())
    assert meta["mode"] == "in_session" and meta["replayable_by_script"] is False


def test_api_path_with_a_fake_client(repo):
    class Msg:
        content = [type("B", (), {"type": "text", "text": "```sql\nSELECT COUNT(*) FROM Customer;\n```"})()]

    class Client:
        class messages:
            @staticmethod
            def create(**kw):
                assert "CREATE TABLE" in kw["system"] and kw["temperature"] == 0
                return Msg()

    answers = llm_adapter.run("fake", "tuning", "prompts/v1.txt", "fake-model", client=Client())
    assert set(answers.values()) == {"SELECT COUNT(*) FROM Customer;"}
    assert json.loads(llm_adapter.meta_path("fake").read_text())["mode"] == "api"


def test_prompt_has_schema_placeholder():
    for p in ("prompts/v1.txt", "prompts/v2.txt"):
        assert "{schema}" in open(p).read()
