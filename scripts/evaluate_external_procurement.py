"""Offline retrieval check against attributed public-procurement notices.

The fixture contains short, author-prepared summaries of externally authored
notices. Labels are not blind or independently adjudicated. No gate or LLM runs.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.corpus import Corpus, CorpusDocument
from app.services.retrieval import Retriever

FIXTURE = ROOT / "evals/external_procurement_v1.json"


def evaluate(path: Path = FIXTURE, *, top_k: int = 3) -> dict:
    raw = path.read_bytes()
    fixture = json.loads(raw)
    documents = fixture["documents"]
    cases = fixture["cases"]
    ids = {doc["id"] for doc in documents}
    if len(ids) != len(documents) or not documents or not cases:
        raise ValueError("documents/cases must be nonempty and document IDs unique")
    if any(not set(case["required"]) <= ids for case in cases):
        raise ValueError("case references an unknown document")
    if any(not doc["source_url"].startswith("https://www.pps.go.kr/") for doc in documents):
        raise ValueError("external source URL is missing or unexpected")

    corpus_docs = tuple(
        CorpusDocument(
            doc["id"], doc["title"], "procurement notice", doc["source_url"],
            "public_summary", doc["text"], doc["text"], None, None, None,
            None, None, fixture["license"], "summary",
        )
        for doc in documents
    )
    corpus = Corpus("external-procurement-v1", hashlib.sha256(raw).hexdigest(),
                    corpus_docs, {doc.document_id: doc for doc in corpus_docs})
    retriever = Retriever(corpus)
    rows = []
    for case in cases:
        required = set(case["required"])
        hits = retriever.search(case["query"], top_k=top_k)
        retrieved = [hit.document.document_id for hit in hits]
        rows.append({
            "id": case["id"], "required": sorted(required), "retrieved": retrieved,
            "missing": sorted(required - set(retrieved)),
    "irrelevant": sorted(set(retrieved) - required),
            "unsupported_question_part": case["unsupported"],
            "expected_hold_by_annotation": case["unsupported"] or not required <= set(retrieved),
        })
    return {
        "fixture_sha256": hashlib.sha256(raw).hexdigest(),
        "scope": fixture["scope"], "annotation": fixture["annotation"],
        "top_k": top_k, "documents": len(documents), "questions": len(cases),
        "retrieval_complete": sum(not row["missing"] for row in rows if row["required"]),
        "retrieval_complete_denominator": sum(bool(row["required"]) for row in rows),
        "irrelevant_hits": sum(len(row["irrelevant"]) for row in rows),
        "cases": rows,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
