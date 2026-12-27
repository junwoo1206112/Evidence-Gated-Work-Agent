"""Compare a shadow exclusion filter using synthetic fixed cases, no gate call."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services.corpus import Corpus, CorpusDocument
from app.services.relevance_candidate_shadow import VERSION, select
from app.services.retrieval import Retriever


def evaluate() -> list[dict]:
    data = json.loads((ROOT / "evals/independent_synthetic_relevance_v1.json").read_text(encoding="utf-8"))
    docs = tuple(CorpusDocument(d["id"], d["title"], d["section"], "https://example.com/" + d["id"],
                 "synthetic_fixture", d["text"], d["text"], None, None, None, None, None,
                 "synthetic fixture", "summary") for d in data["documents"])
    corpus = Corpus("synthetic-v1", "test-only", docs, {doc.document_id: doc for doc in docs})
    retriever = Retriever(corpus)
    rows = []
    for case in data["cases"]:
        expected = set(case["required"])
        hits = retriever.search(case["query"], top_k=5)
        before = {hit.document.document_id for hit in hits}
        after = {hit.document.document_id for hit in select(case["query"], hits)}
        rows.append({"id": case["id"], "unsupported": case["unsupported"],
                     "before_missing": sorted(expected - before), "after_missing": sorted(expected - after),
                     "before_unrelated": sorted(before - expected), "after_unrelated": sorted(after - expected),
                     "selected": sorted(after)})
    return rows


if __name__ == "__main__":
    print(json.dumps({"version": VERSION, "cases": evaluate(),
                      "notice": "Non-authoritative shadow experiment; no gate or model calls."}, ensure_ascii=False, indent=2))
