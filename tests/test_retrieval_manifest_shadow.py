import sqlite3

import pytest

from evals.shadow.retrieval_manifest_shadow import capture, revalidate, store
from tests.test_conflict_guard_shadow import setup_case


def test_isolated_persistence_and_context_revalidation():
    _, hits = setup_case()
    data, digest = capture(hits, corpus_sha256="corpus", config_hash="config", policy_version="v1", as_of="2026-12-06")
    db = sqlite3.connect(":memory:")
    store(db, "run", data)
    args = {"expected_hash": digest, "corpus_sha256": "corpus", "config_hash": "config", "policy_version": "v1", "as_of": "2026-12-06"}
    assert revalidate(db, "run", **args)["status"] == "REVIEW_ONLY"
    assert revalidate(db, "run", **{**args, "policy_version": "v2"})["reason"] == "context_changed"
    assert revalidate(db, "run", **{**args, "corpus_sha256": "other"})["reason"] == "context_changed"
    assert revalidate(db, "run", **{**args, "config_hash": "other"})["reason"] == "context_changed"
    db.execute("UPDATE shadow_manifests SET payload = ? WHERE id = ?", (data + " ", "run"))
    assert revalidate(db, "run", **args)["reason"] == "manifest_changed"
    with pytest.raises(sqlite3.IntegrityError):
        store(db, "run", data)


def test_duplicate_retrieval_hit_is_rejected():
    _, hits = setup_case()
    with pytest.raises(ValueError):
        capture([hits[0], hits[0]], corpus_sha256="c", config_hash="s", policy_version="v", as_of="d")


def test_legacy_database_without_manifest_fails_closed():
    db = sqlite3.connect(":memory:")
    result = revalidate(db, "old", expected_hash="x", corpus_sha256="c", config_hash="s", policy_version="v", as_of="d")
    assert result == {"status": "HOLD", "reason": "missing_manifest"}
