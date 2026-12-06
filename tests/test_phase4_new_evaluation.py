from scripts.evaluate_phase4_new import evaluate


def test_new_corpus_has_hold_and_supported_cases_and_reproducible_hash():
    a = evaluate()
    assert a == evaluate() and len(a["fixture_sha256"]) == 64
    rows = {case["id"]: case for case in a["cases"]}
    assert len(rows) == 10 and rows["mixed_unknown"]["expected"] == "HOLD"
    assert rows["synonym"]["expected"] == "SUPPORTED"
    assert rows["conflict"]["variants"]["baseline"]["category"] == "conflict"
    assert a["summary"]["baseline"]["supported_but_held"] > 0
    assert a["summary"]["baseline"]["cases_with_unrelated_valid"] > 0


def test_comparison_does_not_turn_shadow_filter_into_production_policy():
    rows = {case["id"]: case for case in evaluate()["cases"]}
    for row in rows.values():
        assert set(row["variants"]["shadow_filter"]["retrieved"]).issubset(row["variants"]["baseline"]["retrieved"])


def test_counterexamples_for_shared_source_and_filtered_conflict_trigger():
    rows = {case["id"]: case for case in evaluate()["cases"]}
    assert rows["shared_source"]["variants"]["baseline"]["passed"]
    assert rows["loan_simple"]["variants"]["baseline"]["category"] == "conflict"
    assert rows["loan_simple"]["variants"]["shadow_filter"]["category"] != "conflict"
