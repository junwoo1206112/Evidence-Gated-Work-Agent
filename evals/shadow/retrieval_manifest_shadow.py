"""Experimental persisted top-k manifest; never authorizes workflow actions.

Its SHA-256 is an integrity comparison, not authentication. Trust requires an
independently protected anchor; arbitrary caller-provided hashes are not proof.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from typing import Any

SCHEMA_VERSION = "retrieval-manifest-shadow-v1"


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def capture(hits, *, corpus_sha256: str, config_hash: str, policy_version: str, as_of: str) -> tuple[str, str]:
    if not all(isinstance(v, str) and v for v in (corpus_sha256, config_hash, policy_version, as_of)):
        raise ValueError("context values are required")
    records = []
    seen = set()
    for hit in hits:
        if hit.document.document_id in seen or not all(math.isfinite(x) for x in (hit.score, hit.coverage, hit.bm25)):
            raise ValueError("duplicate id or non-finite score")
        seen.add(hit.document.document_id)
        records.append({"document": hit.document.snapshot(), "score": hit.score, "coverage": hit.coverage,
                        "bm25": hit.bm25, "matched_terms": list(hit.matched_terms)})
    payload = {"schema": SCHEMA_VERSION, "policy_version": policy_version, "corpus_sha256": corpus_sha256,
               "config_hash": config_hash, "as_of": as_of, "hits": records}
    serialized = _canonical(payload)
    return serialized, hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def store(connection: sqlite3.Connection, manifest_id: str, serialized: str) -> None:
    """Use only a caller-owned, isolated test database; never overwrites."""
    if not manifest_id:
        raise ValueError("manifest_id required")
    connection.execute("CREATE TABLE IF NOT EXISTS shadow_manifests (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    connection.execute("INSERT INTO shadow_manifests (id,payload) VALUES (?,?)", (manifest_id, serialized))


def revalidate(connection: sqlite3.Connection, manifest_id: str, *, expected_hash: str,
               corpus_sha256: str, config_hash: str, policy_version: str, as_of: str) -> dict:
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='shadow_manifests'").fetchone():
        return {"status": "HOLD", "reason": "missing_manifest"}
    row = connection.execute("SELECT payload FROM shadow_manifests WHERE id=?", (manifest_id,)).fetchone()
    if not row:
        return {"status": "HOLD", "reason": "missing_manifest"}
    raw = row[0]
    if hashlib.sha256(raw.encode("utf-8")).hexdigest() != expected_hash:
        return {"status": "HOLD", "reason": "manifest_changed"}
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict) or _canonical(payload) != raw:
            raise ValueError("not canonical")
        expected = {"schema": SCHEMA_VERSION, "policy_version": policy_version, "corpus_sha256": corpus_sha256,
                    "config_hash": config_hash, "as_of": as_of}
        if any(payload.get(k) != v for k, v in expected.items()) or not isinstance(payload.get("hits"), list):
            return {"status": "HOLD", "reason": "context_changed"}
    except (ValueError, TypeError):
        return {"status": "HOLD", "reason": "invalid_manifest"}
    return {"status": "REVIEW_ONLY", "reason": None, "hit_count": len(payload["hits"]),
            "notice": "Top-k only; hash is not an authentication or relevance guarantee."}
