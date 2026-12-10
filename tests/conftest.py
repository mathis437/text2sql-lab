import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A scratch copy of the repo layout, so lock files and predictions never touch the real ones."""
    (tmp_path / "data").mkdir()
    for f in ("Chinook_Sqlite.sqlite", "benchmark.jsonl"):
        shutil.copy(ROOT / "data" / f, tmp_path / "data" / f)
    shutil.copytree(ROOT / "prompts", tmp_path / "prompts")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def conn():
    from text2sql import sqlexec

    c = sqlexec.connect(ROOT / "data" / "Chinook_Sqlite.sqlite")
    yield c
    c.close()
