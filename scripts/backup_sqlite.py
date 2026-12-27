"""Operator-only consistent SQLite backup with an integrity and restore probe.

Example: python scripts/backup_sqlite.py data/evidence_gated.db C:/private/agent-backup.db
The destination must not exist. Keep backups private: they include run requests.
This tool needs filesystem access to the *source* DB; it cannot export Render Free.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def _counts(connection: sqlite3.Connection) -> dict[str, int]:
    return {
        name: connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        for name in ("runs", "evidence", "plans", "approvals", "executions", "audit_events")
    }


def _inspect(path: Path) -> dict[str, int]:
    with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as connection:
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError(f"SQLite integrity check failed: {path}")
        return _counts(connection)


def backup(source: Path, destination: Path) -> dict:
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if source == destination or destination.exists():
        raise ValueError("destination must be a new, separate file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_counts = _inspect(source)
    try:
        with (
            closing(sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)) as src,
            closing(sqlite3.connect(destination)) as dst,
        ):
            src.backup(dst)
        backup_counts = _inspect(destination)
        if backup_counts != source_counts:
            raise ValueError("row counts changed while backing up; retry from a quiet source")
        with tempfile.TemporaryDirectory() as directory:
            restored = Path(directory) / "restore-probe.db"
            with (
                closing(sqlite3.connect(destination)) as src,
                closing(sqlite3.connect(restored)) as dst,
            ):
                src.backup(dst)
            if _inspect(restored) != backup_counts:
                raise ValueError("restore probe differs from backup")
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return {
        "backup_path": str(destination),
        "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
        "counts": backup_counts,
        "restore_probe": "passed",
        "scope": "local SQLite copy; no remote Render record preservation implied",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(backup(args.source, args.destination), ensure_ascii=False, indent=2))
