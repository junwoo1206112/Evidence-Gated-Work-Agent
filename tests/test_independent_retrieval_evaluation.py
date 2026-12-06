from scripts.evaluate_independent_retrieval import evaluate


def test_fixture_has_independent_documents_and_composite_cases():
    report = evaluate()
    cases = {c["id"]: c for c in report["cases"]}
    assert len(cases) == 8
    assert set(cases["composite"]["expected"]) == {"d1", "d2"}
    assert cases["mixed_unknown"]["unsupported"]
    assert cases["unavailable"]["expected"] == []


def test_oracle_never_recovers_a_missing_retrieval_hit():
    for case in evaluate()["cases"]:
        assert case["oracle_missing"] == case["missing"]
        assert set(case["oracle_selected"]).issubset(case["selected"])
