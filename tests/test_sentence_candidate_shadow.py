from app.services.sentence_candidate_shadow import select


def test_offsets_preserve_original_sentence_and_decimal():
    text = "요금은 1.5원입니다. 단, 환불은 불가능합니다."
    rows = select("환불 불가능 확인", text)
    assert rows and text[rows[0]["start"]:rows[0]["end"]] == "단, 환불은 불가능합니다."
    assert "1.5" in text


def test_sentence_alone_may_lose_previous_context():
    text = "이 규정은 할인 상품에만 적용됩니다. 환불은 불가능합니다."
    row = select("환불 불가능", text)[0]
    assert "할인 상품" not in text[row["start"]:row["end"]]


def test_irrelevant_or_unmatched_question_returns_no_candidates():
    assert select("화성 보험", "환불은 불가능합니다.") == []
