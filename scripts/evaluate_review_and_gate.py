"""Offline test-only reviewer mistakes and real EvidenceGate evaluation.

Public-tier synthetic records on an explicitly test-only host are counterfactual
fixtures; they are not real sources and are never loaded by the application.
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import Settings
from app.services.corpus import Corpus, CorpusDocument
from app.services.evidence_gate import EvidenceGate
from app.services.relevance_policy_shadow import EvidenceReview, assess
from app.services.retrieval import Retriever

AS_OF = date(2026, 12, 6)


def review_cases() -> list[dict]:
    cases = [
        ("complete", ["cold", "return"], ["cold", "return"], [("d1", "cold", "direct"), ("d2", "return", "direct")]),
        ("missing_topic", ["cold", "return"], ["cold"], [("d1", "cold", "direct")]),
        ("false_direct", ["cold"], ["cold"], [("d3", "cold", "direct")]),
        ("reported_unknown", ["cold"], ["cold"], [("d3", "cold", "unknown")]),
        ("contradiction", ["cold"], ["cold"], [("d1", "cold", "direct"), ("d1", "cold", "unknown")]),
    ]
    return [{"id": ident, "true_topics": truth, "reviewed_topics": reviewed,
             "result": assess(reviewed, [EvidenceReview(*r) for r in reviews], decomposition_complete=True)}
            for ident, truth, reviewed, reviews in cases]


def gate_cases() -> list[dict]:
    payload = json.loads((ROOT / "evals/independent_synthetic_relevance_v1.json").read_text(encoding="utf-8"))
    docs = tuple(CorpusDocument(d["id"], d["title"], d["section"],
                 "https://test.invalid/" + d["id"], "public_summary", d["text"], d["text"],
                 None, None, None, None, None, "counterfactual test fixture", "summary")
                 for d in payload["documents"])
    settings = Settings(db_path=Path(":memory:"), corpus_path=Path("unused"),
                        allowed_hosts=("test.invalid",), min_excerpt_chars=10)

    def run(ident: str, query: str, corpus_docs: tuple[CorpusDocument, ...], expected: set[str]) -> dict:
        corpus = Corpus("test-only", "test-only", corpus_docs, {d.document_id: d for d in corpus_docs})
        hits = Retriever(corpus).search(query, top_k=settings.top_k)
        gate = EvidenceGate(settings, corpus.sha256, corpus_docs).evaluate(ident, hits, AS_OF)
        valid = {check.document_id for check in gate.checks if check.citation_valid}
        return {"id": ident, "retrieved": [h.document.document_id for h in hits],
                "valid": sorted(valid), "missing_expected": sorted(expected - valid),
                "unrelated_valid": sorted(valid - expected), "gate_passed": gate.passed,
                "gate_category": gate.category,
                "invalid_reasons": {c.document_id: list(c.invalid_reasons) for c in gate.checks if c.invalid_reasons}}

    base = run("mixed_unsupported", "냉장 보관 온도와 반품 접수 및 화성 보험 확인해줘", docs, {"d1", "d2"})
    expired = tuple(replace(d, effective_to="2020-01-01") if d.document_id == "d1" else d for d in docs)
    invalid = tuple(replace(d, source_url="http://test.invalid/d1") if d.document_id == "d1" else d for d in docs)
    conflict = tuple(replace(d, policy_key="temp", policy_scope="warehouse", policy_value="2") if d.document_id == "d1"
                     else replace(d, policy_key="temp", policy_scope="warehouse", policy_value="9") if d.document_id == "d3"
                     else d for d in docs)
    return [base, run("cold_unrelated", "냉장 보관 온도 확인해줘", docs, {"d1"}),
            run("expired", "냉장 보관 온도 확인해줘", expired, {"d1"}),
            run("invalid_url", "냉장 보관 온도 확인해줘", invalid, {"d1"}),
            run("conflict", "냉장 보관 온도 확인해줘", conflict, {"d1"})]


if __name__ == "__main__":
    print(json.dumps({"review_cases": review_cases(), "gate_cases": gate_cases(),
                      "notice": "test-only synthetic public-tier records; no real public evidence, network, model or workflow"},
                     ensure_ascii=False, indent=2))
