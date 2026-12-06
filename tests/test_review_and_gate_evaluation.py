from scripts.evaluate_review_and_gate import gate_cases, review_cases


def test_reviewer_limitations_are_visible_not_hidden():
    cases = {c["id"]: c for c in review_cases()}
    assert cases["complete"]["result"]["status"] == "REVIEW_CANDIDATE"
    # These are documented failures of the non-authoritative diagnostic.
    assert cases["missing_topic"]["result"]["status"] == "REVIEW_CANDIDATE"
    assert cases["false_direct"]["result"]["status"] == "REVIEW_CANDIDATE"
    assert cases["reported_unknown"]["result"]["status"] == "HOLD"
    assert cases["contradiction"]["result"]["status"] == "HOLD"


def test_actual_gate_handles_specific_fixture_invalidity():
    cases = {c["id"]: c for c in gate_cases()}
    assert cases["cold_unrelated"]["gate_passed"]
    assert "d3" in cases["cold_unrelated"]["unrelated_valid"]
    assert "superseded" in cases["expired"]["invalid_reasons"]["d1"]
    assert "url_not_https" in cases["invalid_url"]["invalid_reasons"]["d1"]
    assert cases["conflict"]["gate_category"] == "conflict"
    assert not cases["conflict"]["gate_passed"]
