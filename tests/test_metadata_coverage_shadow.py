from dataclasses import replace

from app.services.metadata_coverage_shadow import inspect
from tests.test_conflict_guard_shadow import setup_case


def test_unannotated_or_partially_annotated_documents_are_unknown():
    _, hits = setup_case()
    doc = hits[0].document
    result = inspect([replace(doc, policy_key=None, policy_scope=None, policy_value=None),
                      replace(doc, document_id="partial", policy_key="x", policy_scope=None, policy_value="2")])
    assert result["status"] == "UNKNOWN"
    assert result["missing_metadata"] == [doc.document_id]
    assert result["partial_metadata"] == ["partial"]


def test_complete_metadata_does_not_claim_safety():
    _, hits = setup_case()
    doc = replace(hits[0].document, policy_key="key", policy_scope="all", policy_value="2")
    assert inspect([doc])["status"] == "REVIEW_ONLY"
    assert inspect([])["status"] == "UNKNOWN"
