import collections

from text2sql import benchmark, compare


def test_benchmark_is_deterministic(conn):
    a, b = benchmark.build(), benchmark.build()
    assert benchmark.fingerprint(a) == benchmark.fingerprint(b)


def test_committed_benchmark_matches_a_rebuild():
    assert benchmark.fingerprint(benchmark.load()) == benchmark.fingerprint(benchmark.build())


def test_splits_are_disjoint_and_stratified():
    items = benchmark.load()
    tuning = {i["id"] for i in items if i["split"] == "tuning"}
    frozen = {i["id"] for i in items if i["split"] == "frozen"}
    assert tuning and frozen and not tuning & frozen
    by = collections.defaultdict(list)
    for i in items:
        by[i["family"]].append(i["split"])
    multi = {f: s for f, s in by.items() if len(s) >= 2}
    assert all(set(s) == {"tuning", "frozen"} for s in multi.values()), "a family with 2+ items appears in both splits"
    # known limit, documented in the README: tie filtering left one family with a single item
    assert [f for f, s in by.items() if len(s) < 2] == ["top_genre_each_year"]


def test_gold_is_non_empty_and_stable(conn):
    for it in benchmark.load():
        verdict, _ = compare.grade(it["gold_sql"], it["gold_sql"], it["ordered"], conn)
        assert verdict == "correct", it["id"]
        assert it["gold_rows"], it["id"]


def test_questions_do_not_leak_sql():
    for it in benchmark.load():
        q = it["question"].lower()
        assert "select " not in q and " join " not in q
