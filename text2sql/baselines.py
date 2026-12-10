"""A deliberately weak baseline: count the rows of the first table the question names."""
from __future__ import annotations

import re

TABLES = ["Customer", "Invoice", "Track", "Album", "Artist", "Employee", "Genre", "Playlist"]


def trivial_sql(question: str) -> str:
    q = question.lower()
    best = None
    for t in TABLES:
        m = re.search(rf"\b{t.lower()}s?\b", q)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), t)
    return f"SELECT COUNT(*) FROM {best[1]}" if best else "SELECT 1"
