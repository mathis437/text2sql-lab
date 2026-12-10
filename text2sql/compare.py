"""Execution accuracy: does the predicted query return the gold result?

Rules (kept deliberately simple and written down):
- column names are ignored, column order is ignored;
- numbers are compared after rounding to 2 decimals, and 3 equals 3.0;
- strings must match exactly after trimming;
- extra or missing columns, extra or missing rows are wrong;
- row order only matters when the item is marked `ordered`."""
from __future__ import annotations

import itertools
import sqlite3
from collections import Counter

from . import sqlexec

MAX_PERM_COLS = 6


def norm_value(v):
    if v is None:
        return ("n",)
    if isinstance(v, (int, float)):
        return ("x", round(float(v), 2) + 0.0)
    return ("s", str(v).strip())


def norm_rows(rows):
    return [tuple(norm_value(v) for v in r) for r in rows]


def _same(gold, pred, ordered):
    return gold == pred if ordered else Counter(gold) == Counter(pred)


def results_match(gold_rows, pred_rows, ordered: bool = False) -> bool:
    g, p = norm_rows(gold_rows), norm_rows(pred_rows)
    if len(g) != len(p):
        return False
    if not g:
        return True
    if len(g[0]) != len(p[0]):
        return False
    ncol = len(g[0])
    if _same(g, p, ordered):
        return True
    if ncol > MAX_PERM_COLS:
        return False
    for perm in itertools.permutations(range(ncol)):
        if perm == tuple(range(ncol)):
            continue
        if _same(g, [tuple(r[i] for i in perm) for r in p], ordered):
            return True
    return False


def diagnose(gold_rows, pred_rows, ordered: bool = False) -> str:
    """Automatic label for a wrong result."""
    if len(gold_rows) != len(pred_rows):
        return "wrong_row_count"
    if gold_rows and len(gold_rows[0]) != len(pred_rows[0]):
        return "wrong_column_count"
    if ordered and results_match(gold_rows, pred_rows, ordered=False):
        return "wrong_order"
    return "wrong_values"


def grade(gold_sql: str, pred_sql: str, ordered: bool = False, conn: sqlite3.Connection | None = None):
    """Return (verdict, detail). verdict is `correct` or one failure label."""
    conn = conn or sqlexec.connect()
    _, gold_rows = sqlexec.run(gold_sql, conn)
    if pred_sql is None or not str(pred_sql).strip():
        return "no_answer", ""
    try:
        _, pred_rows = sqlexec.run(pred_sql, conn)
    except sqlexec.SqlRefused as e:
        return "refused", str(e)
    except sqlexec.SqlTimeout as e:
        return "timeout", str(e)
    except sqlite3.Error as e:
        return "sql_error", str(e)
    if results_match(gold_rows, pred_rows, ordered):
        return "correct", ""
    return diagnose(gold_rows, pred_rows, ordered), ""
