from dataclasses import replace
from datetime import date
from pathlib import Path

from app.config import Settings
from app.services.corpus import Corpus, CorpusDocument
from app.services.evidence_gate import EvidenceGate
from app.services.relevance_candidate_shadow import select
from app.services.retrieval import Retriever


def test_filtered_contradiction_still_visible_to_full_corpus_conflict_scan():
    def doc(ident, section, value):
        text = f"{section}은 시험 규정에 따라 {value}도로 관리한다."
        return CorpusDocument(ident, "테스트 보관 규정", section, f"https://test.invalid/{ident}",
                              "public_summary", text, text, "temp", "warehouse", value, None, None,
                              "synthetic only", "summary")
    docs = (doc("cold", "냉장 보관 온도", "2"), doc("frozen", "냉동 보관 온도", "9"))
    corpus = Corpus("test", "test", docs, {d.document_id: d for d in docs})
    settings = Settings(db_path=Path(":memory:"), corpus_path=Path("unused"),
                        allowed_hosts=("test.invalid",), min_excerpt_chars=10)
    hits = Retriever(corpus).search("냉장 보관 온도", 5)
    filtered = select("냉장 보관 온도", hits)
    assert {h.document.document_id for h in filtered} == {"cold"}
    result = EvidenceGate(settings, corpus.sha256, docs).evaluate("test", filtered, date(2026, 12, 6))
    assert result.category == "conflict" and not result.passed


def test_conflict_scan_cannot_detect_metadata_missing_from_both_records():
    # Without shared metadata, the gate has no principled way to infer conflict.
    from scripts.evaluate_review_and_gate import gate_cases
    result = {c["id"]: c for c in gate_cases()}["cold_unrelated"]
    assert result["gate_passed"] and result["unrelated_valid"]
