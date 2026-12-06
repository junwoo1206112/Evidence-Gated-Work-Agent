"""Captured retrieval scope. Hash comparison detects changes, not an active DB attacker."""
from app.textutil import canonical_json, sha256_text


def capture(request, hits, documents, *, as_of, corpus_hash, config_hash, scan_floor):
    hits = tuple(hits)
    docs = tuple(documents)
    keys = {(h.document.policy_key, h.document.policy_scope or "") for h in hits
            if h.document.policy_key and h.score >= scan_floor}
    targets = [d.snapshot() for d in docs if (d.policy_key, d.policy_scope or "") in keys]
    missing = [d.document_id for d in docs if not all((d.policy_key, d.policy_scope, d.policy_value, d.effective_from))]
    payload = {"schema": "conflict-manifest-v1", "request_sha256": sha256_text(request),
               "as_of": as_of, "corpus_hash": corpus_hash, "config_hash": config_hash,
               "scan_floor": scan_floor,
               "hits": [{"document": h.document.snapshot(), "score": h.score,
                         "coverage": h.coverage, "bm25": h.bm25,
                         "matched_terms": list(h.matched_terms)} for h in hits],
               "conflict_targets": sorted(targets, key=lambda x: x["document_id"]),
               "missing_metadata": sorted(missing),
               "unclassified_documents": sorted((d.snapshot() for d in docs if d.document_id in missing),
                                                key=lambda d: d["document_id"]),
               "corpus_document_count": len(docs)}
    raw = canonical_json(payload)
    return raw, sha256_text(raw)
