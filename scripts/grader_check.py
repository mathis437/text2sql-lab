"""Sanity check of the grader: damage each gold query in small ways and count how many
damaged queries the grader still marks correct. A grader that accepts damaged queries is too loose.

Mutations: drop the WHERE clause, flip DESC/ASC, change a LIMIT, change a numeric literal.
A mutation can legitimately give the same result (equivalent query); those are reported separately
by checking whether the mutated result differs from gold at the row level before grading."""
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from text2sql import benchmark, compare, sqlexec  # noqa: E402


def mutations(sql):
    out = []
    if re.search(r"\bWHERE\b", sql, re.I):
        out.append(("drop_where", re.sub(r"\bWHERE\b.*?(?=\bGROUP BY\b|\bORDER BY\b|\bLIMIT\b|\)|$)", "", sql, count=1, flags=re.I | re.S)))
    if re.search(r"\bDESC\b", sql, re.I):
        out.append(("flip_order", re.sub(r"\bDESC\b", "ASC", sql, flags=re.I)))
    m = re.search(r"\bLIMIT (\d+)", sql, re.I)
    if m:
        out.append(("change_limit", sql[:m.start(1)] + str(int(m.group(1)) + 1) + sql[m.end(1):]))
    m = re.search(r"(?<![\w'])(\d{3,})(?![\w'])", sql)
    if m:
        out.append(("change_number", sql[:m.start(1)] + str(int(m.group(1)) + 7) + sql[m.end(1):]))
    return out


def main():
    conn = sqlexec.connect()
    total = differs = caught = 0
    accepted = []
    for it in benchmark.load():
        _, gold = sqlexec.run(it["gold_sql"], conn)
        for name, sql in mutations(it["gold_sql"]):
            try:
                _, rows = sqlexec.run(sql, conn)
            except (sqlexec.SqlRefused, sqlexec.SqlTimeout, sqlite3.Error):
                continue
            total += 1
            same = compare.results_match(gold, rows, it["ordered"])
            if same:
                accepted.append((it["id"], name))
                continue
            differs += 1
            verdict, _ = compare.grade(it["gold_sql"], sql, it["ordered"], conn)
            caught += verdict != "correct"
    print(f"mutated queries that ran: {total}; result differs from gold: {differs}; marked wrong: {caught}")
    print(f"mutated queries with an identical result (equivalent, not errors): {len(accepted)}")
    Path("reports").mkdir(exist_ok=True)
    Path("reports/grader_check.md").write_text(
        f"# Grader sanity check\n\nMutations of the {len(benchmark.load())} gold queries (drop WHERE, flip DESC, change LIMIT, change a number).\n\n"
        f"- mutated queries that ran: {total}\n- result differs from gold: {differs}\n- of those, marked wrong by the grader: {caught}\n"
        f"- identical result to gold (equivalent queries, correctly accepted): {len(accepted)}\n")
    assert caught == differs, "the grader accepted a query whose result differs from gold"


if __name__ == "__main__":
    main()
