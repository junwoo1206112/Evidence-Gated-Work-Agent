import json
import sqlite3

import pytest

from app.db import Database
from scripts.backup_sqlite import backup
from scripts.evaluate_external_procurement import FIXTURE, evaluate


def test_external_fixture_has_traceable_sources_and_composite_cases():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len({doc["source_url"] for doc in fixture["documents"]}) == len(fixture["documents"])
    assert all(doc["source_date"] and doc["text"] for doc in fixture["documents"])
    assert any(len(case["required"]) > 1 for case in fixture["cases"])
    assert any(case["required"] and case["unsupported"] for case in fixture["cases"])
    assert any(not case["required"] and case["unsupported"] for case in fixture["cases"])
    report = evaluate()
    assert report["questions"] == len(fixture["cases"])
    assert report["retrieval_complete_denominator"] == sum(bool(c["required"]) for c in fixture["cases"])


def test_sqlite_backup_is_restorable_and_never_overwrites(tmp_path):
    source = tmp_path / "source.db"
    Database(source).initialize()
    with sqlite3.connect(source) as connection:
        connection.execute(
            "INSERT INTO runs(run_id,user_request,status,created_at,updated_at,as_of,demo_mode,corpus_sha256,config_hash) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            ("run-1", "private request", "DRAFT", "2026-12-15", "2026-12-15", "2026-12-15", "none", "x", "y"),
        )
    destination = tmp_path / "backup.db"
    result = backup(source, destination)
    assert result["counts"]["runs"] == 1
    assert result["restore_probe"] == "passed"
    with sqlite3.connect(destination) as connection:
        assert connection.execute("SELECT user_request FROM runs").fetchone()[0] == "private request"
    with pytest.raises(ValueError, match="new, separate"):
        backup(source, destination)
