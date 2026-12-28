"""Whole-corpus metadata inventory for offline review, never a gate decision."""
from collections import defaultdict


def inspect(documents, retrieved_ids) -> dict:
    grouped = defaultdict(list)
    missing = []
    ids = set(retrieved_ids)
    for doc in documents:
        if not doc.policy_key or not doc.policy_scope or not doc.policy_value:
            missing.append(doc.document_id)
        else:
            grouped[(doc.policy_key, doc.policy_scope)].append(doc)
    groups = []
    for (key, scope), docs in sorted(grouped.items()):
        if not any(d.document_id in ids for d in docs):
            groups.append({"key": key, "scope": scope, "document_ids": sorted(d.document_id for d in docs)})
    return {"status": "UNKNOWN", "unreached_groups": groups, "incomplete_metadata": sorted(missing),
            "notice": "Raw inventory; no relevance, validity, conflict, or coverage judgment."}
