"""Report incomplete conflict metadata; absence is uncertainty, not proof."""


def inspect(documents) -> dict:
    documents = tuple(documents)
    missing = []
    partial = []
    for doc in documents:
        fields = (doc.policy_key, doc.policy_scope, doc.policy_value)
        if not any(fields):
            missing.append(doc.document_id)
        elif not all(fields):
            partial.append(doc.document_id)
    return {"status": "UNKNOWN" if not documents or missing or partial else "REVIEW_ONLY",
            "missing_metadata": sorted(missing), "partial_metadata": sorted(partial),
            "notice": "Metadata completeness does not establish conflict coverage, relevance, or correctness."}
