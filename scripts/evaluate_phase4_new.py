"""Reproducible offline synthetic comparison; NEVER production evidence."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import Settings
from app.services.corpus import Corpus, CorpusDocument
from app.services.evidence_gate import EvidenceGate
from app.services.retrieval import Retriever
from evals.shadow.relevance_candidate_shadow import select

FIXTURE = ROOT / "evals/phase4_new_synthetic_v1.json"


def evaluate() -> dict:
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    docs = tuple(CorpusDocument(d["id"], "가상 도서관 규정", d["section"], d["url"],
                 "public_summary", d["sentence"], d["sentence"], d.get("policy_key"),
                 d.get("policy_scope"), d.get("policy_value"), None, d.get("effective_to"),
                 "test-only synthetic", "summary") for d in fixture["documents"])
    corpus = Corpus(fixture["version"], hashlib.sha256(raw).hexdigest(), docs, {d.document_id: d for d in docs})
    settings = Settings(db_path=Path(":memory:"), corpus_path=Path("unused"),
                        allowed_hosts=("test.invalid",), min_excerpt_chars=10)
    gate = EvidenceGate(settings, corpus.sha256, docs)
    retriever = Retriever(corpus)
    rows = []
    for case in fixture["cases"]:
        hits = retriever.search(case["query"], top_k=settings.top_k)
        expected = set(case["required"])
        variants = {}
        for name, selected in (("baseline", hits), ("shadow_filter", select(case["query"], hits))):
            outcome = gate.evaluate(case["id"], selected, date(2026, 12, 6))
            valid = {c.document_id for c in outcome.checks if c.citation_valid}
            variants[name] = {"retrieved": [h.document.document_id for h in selected],
                              "valid": sorted(valid), "missing_expected": sorted(expected - valid),
                              "unrelated_valid": sorted(valid - expected), "passed": outcome.passed,
                              "category": outcome.category}
        rows.append({"id": case["id"], "expected": case["expected"], "reason": case["reason"], "variants": variants})
    summary = {}
    for name in ("baseline", "shadow_filter"):
        summary[name] = {
            "cases_with_missing_expected": sum(bool(row["variants"][name]["missing_expected"]) for row in rows),
            "cases_with_unrelated_valid": sum(bool(row["variants"][name]["unrelated_valid"]) for row in rows),
            "expected_hold_but_passed": sum(row["expected"] == "HOLD" and row["variants"][name]["passed"] for row in rows),
            "supported_but_held": sum(row["expected"] == "SUPPORTED" and not row["variants"][name]["passed"] for row in rows),
        }
    return {"fixture_sha256": corpus.sha256, "fixture_version": fixture["version"], "summary": summary,
            "notice": "test-only public-tier synthetic data; not real sources or production gate changes",
            "cases": rows}


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
