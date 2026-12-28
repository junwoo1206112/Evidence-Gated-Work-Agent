from __future__ import annotations

import pytest

from app.services.corpus import Corpus, CorpusDocument, load_corpus
from app.services.retrieval import (
    Retriever,
    english_morph_forms,
    korean_bigrams,
    strip_particle,
)
from tests.conftest import (
    CONFLICT_REQUEST,
    CORPUS_PATH,
    INSUFFICIENT_REQUEST,
    LOW_SCORE_REQUEST,
    SUFFICIENT_REQUEST,
)

ALLOWED = ("law.go.kr", "www.law.go.kr", "example.com")


@pytest.fixture
def corpus():
    return load_corpus(CORPUS_PATH, allowed_hosts=ALLOWED, min_excerpt_chars=40)


@pytest.fixture
def retriever(corpus):
    return Retriever(corpus)


def ids(hits):
    return [hit.document.document_id for hit in hits]


def test_query_local_cache_preserves_prechange_scores(retriever) -> None:
    # Captured from the prior, uncached Retriever for these two fixed queries.
    assert [(hit.document.document_id, hit.score, hit.coverage, hit.bm25)
            for hit in retriever.search(SUFFICIENT_REQUEST, top_k=3)] == [
        ("pps-facility-contract-delay", 1.0, 1.0, 23.381),
        ("pps-facility-contract-guarantee", 0.5319, 0.4493, 15.7535),
        ("pps-price-change", 0.4153, 0.4493, 2.6723),
    ]
    assert [(hit.document.document_id, hit.score, hit.coverage, hit.bm25)
            for hit in retriever.search(CONFLICT_REQUEST, top_k=3)] == [
        ("fixture-goods-guarantee-10", 1.0, 1.0, 16.2598),
        ("fixture-goods-guarantee-5", 1.0, 1.0, 16.2955),
        ("fixture-goods-guarantee-old", 0.6733, 0.6156, 13.0636),
    ]


def test_particle_and_stopword_stripping() -> None:
    assert strip_particle("계약보증금과") == "계약보증금"
    assert strip_particle("지연배상금을") == "지연배상금"
    assert strip_particle("기준으로") == "기준"
    assert strip_particle("서울") == "서울"
    assert Retriever.query_terms("계약보증금과 지연배상금을 확인해 초안을 작성해줘") == [
        "계약보증금",
        "지연배상금",
    ]


def test_korean_bigrams() -> None:
    assert korean_bigrams("계약") == ["계약"]
    assert korean_bigrams("계약보증금") == ["계약", "약보", "보증", "증금"]
    assert korean_bigrams("A") == []


def test_sufficient_query_matches_two_public_documents(retriever) -> None:
    hits = retriever.search(SUFFICIENT_REQUEST, top_k=5)
    found = ids(hits)
    assert "pps-facility-contract-delay" in found
    assert "pps-facility-contract-guarantee" in found
    assert hits[0].score > 0.6
    # The score must be absolute, not min-max normalized: only the top hit may
    # reach 1.0 and the runner-up must remain visibly lower.
    assert hits[1].score < 0.9


def test_conflict_query_reaches_contradictory_fixtures(retriever) -> None:
    hits = retriever.search(CONFLICT_REQUEST, top_k=5)
    found = ids(hits)
    assert "fixture-goods-guarantee-10" in found
    assert "fixture-goods-guarantee-5" in found
    top = [hit for hit in hits if hit.document.document_id.startswith("fixture-goods-guarantee")][:2]
    assert all(hit.score >= 0.42 for hit in top)


def test_low_score_query_stays_below_threshold(retriever) -> None:
    hits = retriever.search(LOW_SCORE_REQUEST, top_k=5)
    assert hits
    assert all(hit.score < 0.42 for hit in hits)


def test_insufficient_query_stays_below_threshold(retriever) -> None:
    hits = retriever.search(INSUFFICIENT_REQUEST, top_k=5)
    assert all(hit.score < 0.42 for hit in hits)


def test_domain_out_query_has_no_candidates(retriever) -> None:
    assert retriever.search("오늘 점심 메뉴 추천", top_k=5) == []


def test_search_order_is_deterministic(retriever) -> None:
    first = [(hit.document.document_id, hit.score) for hit in retriever.search(SUFFICIENT_REQUEST, top_k=5)]
    second = [(hit.document.document_id, hit.score) for hit in retriever.search(SUFFICIENT_REQUEST, top_k=5)]
    assert first == second


def test_query_without_content_terms_returns_empty(retriever) -> None:
    assert retriever.search("확인해 작성해줘", top_k=5) == []


def test_matched_terms_are_reported_for_explainability(retriever) -> None:
    hits = retriever.search(SUFFICIENT_REQUEST, top_k=1)
    assert hits[0].matched_terms


def test_english_morphology_is_explicit_opt_in_and_preserves_default(corpus) -> None:
    with pytest.raises(ValueError, match="requires English lexical mode"):
        Retriever(corpus, english_morphology=True)
    query = SUFFICIENT_REQUEST
    before = Retriever(corpus).search(query)
    after = Retriever(corpus, english_lexical=False, english_morphology=False).search(query)
    assert before == after


def test_english_morphology_only_folds_lowercase_words() -> None:
    entries = (
        ("plain", "companies operate services"),
        ("proper", "Companies Operate Services"),
        ("acronym", "API200 profits"),
    )
    docs = tuple(
        CorpusDocument(name, "", "", "https://example.com", "public_summary", "", content,
                       None, None, None, None, None, "test", "source_chunk")
        for name, content in entries
    )
    corpus = Corpus("test", "test", docs, {doc.document_id: doc for doc in docs})
    baseline = Retriever(corpus, english_lexical=True)
    candidate = Retriever(corpus, english_lexical=True, english_morphology=True)
    assert baseline.search("company operating service") == []
    assert ids(candidate.search("company operating service")) == ["plain"]
    assert candidate.search("Company Operating Service") == []
    assert candidate.search("API201") == []
    assert english_morph_forms("2026s") == frozenset({"2026s"})
    assert english_morph_forms("NASA") == frozenset({"NASA"})
