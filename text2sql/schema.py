"""Schema text shown to the model, read from the database itself."""
from __future__ import annotations

from . import sqlexec


def schema_text(db_path=sqlexec.DB_PATH) -> str:
    conn = sqlexec.connect(db_path)
    rows = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND sql IS NOT NULL ORDER BY name").fetchall()
    conn.close()
    out = []
    for (sql,) in rows:
        out.append(" ".join(sql.split()))
    return "\n".join(out)
