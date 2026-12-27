"""Independent synthetic cases: annotations are not model or real-document results."""
from app.services.relevance_policy_shadow import EvidenceReview as R
from app.services.relevance_policy_shadow import assess


def test_direct_reviews_cover_composite_question_only_as_candidate():
    result = assess(["delivery", "return"], [R("a", "delivery", "direct"), R("b", "return", "direct")], decomposition_complete=True)
    assert result["status"] == "REVIEW_CANDIDATE"
    assert "승인" in result["notice"]


def test_unreviewed_or_missing_topic_is_hold():
    assert assess(["delivery"], [R("a", "delivery", "direct")])["status"] == "HOLD"
    result = assess(["delivery", "return"], [R("a", "delivery", "direct")], decomposition_complete=True)
    assert result["status"] == "HOLD" and result["uncovered_topics"] == ["return"]


def test_irrelevant_and_unknown_evidence_cannot_be_hidden_by_direct_evidence():
    for verdict in ("indirect", "unknown"):
        result = assess(["delivery"], [R("a", "delivery", "direct"), R("b", "delivery", verdict)], decomposition_complete=True)
        assert result["status"] == "HOLD"


def test_duplicate_conflicting_unrecognized_and_empty_annotations_hold():
    for topics, reviews in [([], []), (["x", "x"], [R("a", "x", "direct")]),
                            (["x"], [R("a", "x", "direct"), R("a", "x", "unknown")]),
                            (["x"], [R("a", "other", "direct")]),
                            (["x"], [R("", "x", "direct")]),
                            (["x"], [R("a", "x", "unsupported")])]:
        assert assess(topics, reviews, decomposition_complete=True)["status"] == "HOLD"


def test_equal_document_for_two_topics_is_not_independent_source_proof():
    result = assess(["date", "amount"], [R("same", "date", "direct"), R("same", "amount", "direct")], decomposition_complete=True)
    assert result["status"] == "REVIEW_CANDIDATE"
    assert "독립성" in result["notice"]
