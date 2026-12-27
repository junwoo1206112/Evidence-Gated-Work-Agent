"""Non-authoritative comparison preserving pre-filter conflict observations.

No GatePass is returned. Never use this diagnostic to authorize an action.
The same full corpus must be supplied to the actual gate by the caller.
"""
from __future__ import annotations


def compare(gate, run_id, original_hits, filtered_hits, as_of):
    original_hits = list(original_hits)
    filtered_hits = list(filtered_hits)
    # Require original object identity, so the candidate cannot insert or
    # silently replace hit scores/metadata in this diagnostic.
    if len({id(h) for h in filtered_hits}) != len(filtered_hits) or any(
        not any(hit is original for original in original_hits) for hit in filtered_hits
    ):
        raise ValueError("filtered hits must be a unique subset of the original hits")
    before = gate.evaluate(run_id, original_hits, as_of)
    after = gate.evaluate(run_id, filtered_hits, as_of)
    if before.category == "conflict":
        disposition = "HOLD_ORIGINAL_CONFLICT"
    elif not after.passed:
        disposition = "HOLD_FILTERED_GATE"
    else:
        disposition = "REVIEW_ONLY"
    return {"disposition": disposition, "original_category": before.category,
            "filtered_category": after.category,
            "notice": "Non-authoritative; no relevance, completeness, independence or approval guarantee."}
