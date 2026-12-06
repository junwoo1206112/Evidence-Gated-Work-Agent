"""Synthetic documents independent of the existing 14-document corpus."""
from dataclasses import dataclass

from app.services.relevance_shadow import diagnose


@dataclass(frozen=True)
class Doc:
    document_id: str
    section: str
    source_url: str


DOCS = [Doc("delivery", "납기 일정", "https://example.com/shared"),
        Doc("return", "반품 절차", "https://example.com/shared"),
        Doc("inspection", "출하 검수", "https://example.com/other")]


def test_exact_section_terms_observed_with_shared_source_warning():
    report = diagnose("납기 일정과 반품 절차를 확인해줘", DOCS)
    assert {x["document_id"] for x in report["document_matches"]} == {"delivery", "return"}
    assert report["shared_url_groups"] == [["delivery", "return"]]
    assert report["status"] == "NON_AUTHORITATIVE_DIAGNOSTIC"


def test_unsupported_topic_and_numeric_claim_remain_unrecognized():
    report = diagnose("납기 일정과 화성 보험 2038 기준을 확인해줘", DOCS)
    assert {"화성", "보험", "2038"}.issubset(report["unrecognized_query_terms"])
    assert {x["document_id"] for x in report["document_matches"]} == {"delivery"}


def test_common_bigram_is_not_a_section_token_match():
    report = diagnose("출하관제 정책을 확인해줘", DOCS)
    assert report["document_matches"] == []
    assert "출하관제" in report["unrecognized_query_terms"]


def test_empty_matches_never_grant_authority():
    report = diagnose("우주 여행 보험", [])
    assert report["document_matches"] == []
    assert report["status"] == "NON_AUTHORITATIVE_DIAGNOSTIC"
    assert "passed" not in report and "allowed" not in report


def test_single_digit_and_negation_are_not_discarded():
    report = diagnose("반품 5 10 안 못 가능", DOCS)
    assert {"5", "10", "안", "못"}.issubset(report["unrecognized_query_terms"])


def test_unsupported_script_and_decimal_are_not_silently_lost():
    report = diagnose("반품 절차 和解 1.5%", DOCS)
    assert report["tokenization_incomplete"] is True
    assert "1.5" in report["unrecognized_query_terms"]
    assert "1" not in report["unrecognized_query_terms"]
