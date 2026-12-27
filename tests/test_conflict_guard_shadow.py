from datetime import date
from pathlib import Path

import pytest

from app.config import Settings
from app.services.conflict_guard_shadow import compare
from app.services.corpus import Corpus, CorpusDocument
from app.services.evidence_gate import EvidenceGate
from app.services.relevance_candidate_shadow import select
from app.services.retrieval import Retriever


def setup_case():
    def doc(ident, section, key, value):
        text = f"{section}의 가상 정책 값은 {value}이며 문서에 기재되어 있다."
        return CorpusDocument(ident, "가상 문서", section, "https://test.invalid/" + ident,
                              "public_summary", text, text, key, "all" if key else None,
                              value if key else None, None, None, "synthetic", "summary")
    docs = (doc("cold", "냉장 보관 온도", None, "2"),
            doc("other", "냉동 보관 온도", "temp", "3"),
            doc("contradiction", "냉동 관리", "temp", "9"))
    corpus = Corpus("fixture", "fixture", docs, {d.document_id: d for d in docs})
    settings = Settings(db_path=Path(":memory:"), corpus_path=Path("unused"),
                        allowed_hosts=("test.invalid",), min_excerpt_chars=10)
    hits = Retriever(corpus).search("냉장 보관 온도", 5)
    return EvidenceGate(settings, corpus.sha256, docs), hits


def test_pre_filter_conflict_cannot_disappear_from_diagnostic():
    gate, hits = setup_case()
    selected = select("냉장 보관 온도", hits)
    result = compare(gate, "r", hits, selected, date(2026, 12, 6))
    assert result["original_category"] == "conflict"
    assert result["filtered_category"] != "conflict"
    assert result["disposition"] == "HOLD_ORIGINAL_CONFLICT"


def test_no_foreign_or_duplicate_hits_and_no_gatepass():
    gate, hits = setup_case()
    with pytest.raises(ValueError):
        compare(gate, "r", hits, [hits[0], hits[0]], date(2026, 12, 6))
    assert "passed" not in compare(gate, "r", hits, [], date(2026, 12, 6))
