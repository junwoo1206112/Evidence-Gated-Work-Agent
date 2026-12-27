from types import SimpleNamespace

from app.services.relevance_candidate_shadow import select
from scripts.evaluate_relevance_candidate import evaluate


def hit(section):
    return SimpleNamespace(document=SimpleNamespace(section=section))


def test_filter_excludes_cold_freezer_and_never_adds_hits():
    hits = [hit("냉장 보관 온도"), hit("냉동 보관 온도")]
    assert select("냉장 보관 온도 확인", hits) == hits[:1]
    assert select("기타", hits) == []


def test_filter_failures_are_explicit_and_not_a_gate():
    rows = {row["id"]: row for row in evaluate()}
    assert rows["cold"]["after_unrelated"] == []
    assert rows["negation"]["after_missing"] == ["d4"]
    assert rows["mixed_unknown"]["unsupported"] and rows["mixed_unknown"]["selected"]


def test_unseen_examples_do_not_imply_semantic_relevance():
    relevant = hit("결제 취소 절차")
    assert select("결제 환불 방법", [relevant]) == []  # synonym, false exclusion
    unrelated = hit("결제 취소 절차")
    assert select("결제 취소 절차는 허용되지 않는가", [unrelated]) == [unrelated]
    # Matching terms alone cannot tell whether a negated claim is supported.
