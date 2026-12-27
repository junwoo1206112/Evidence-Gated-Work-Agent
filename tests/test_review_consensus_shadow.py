from app.services.review_consensus_shadow import Reviewer, assess
from app.services.review_consensus_shadow import SpanReview as S


def reviewers(left, right):
    return (Reviewer("reviewer-a", tuple(left)), Reviewer("reviewer-b", tuple(right)))


def test_full_coverage_and_evidence_agreement_only_produce_candidate():
    q = "냉장 보관과 반품"
    a = [S(0, 6, ("cold",)), S(6, len(q), ("return",))]
    assert assess(q, reviewers(a, a), frozenset({"cold", "return"}))["status"] == "REVIEW_CANDIDATE"


def test_omitted_overlap_disagreement_and_unknown_evidence_hold():
    q = "냉장과 반품"
    full = [S(0, 3, ("cold",)), S(3, len(q), ("return",))]
    for left, right in [([full[0]], [full[0]]), ([S(0, 4, ("cold",)), full[1]], full),
                        (full, [S(0, 3, ("cold",)), S(3, len(q), ("cold",))]),
                        ([S(0, len(q), ("unknown",))], [S(0, len(q), ("unknown",))])]:
        assert assess(q, reviewers(left, right), frozenset({"cold", "return"}))["status"] == "HOLD"


def test_same_reviewer_and_unsupported_empty_mapping_hold():
    q = "냉장 및 우주 보험"
    span = (S(0, len(q), ()),)
    assert assess(q, (Reviewer("a", span), Reviewer("a", span)), frozenset())["status"] == "HOLD"


def test_shared_misjudgment_is_explicit_limitation():
    q = "냉장 및 우주 보험"
    span = [S(0, len(q), ("cold",))]
    result = assess(q, reviewers(span, span), frozenset({"cold"}))
    assert result["status"] == "REVIEW_CANDIDATE"
    assert "의미" in result["notice"]
    assert q not in str(result)
