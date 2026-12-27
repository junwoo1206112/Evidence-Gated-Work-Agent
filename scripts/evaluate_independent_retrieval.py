"""Offline diagnostic: ranker versus an oracle annotation filter, not a gate."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services.corpus import Corpus, CorpusDocument
from app.services.retrieval import Retriever

FIXTURE = ROOT / "evals/independent_synthetic_relevance_v1.json"


def evaluate(path: Path = FIXTURE) -> dict:
    raw = path.read_bytes()
    data = json.loads(raw)
    docs = []
    for item in data["documents"]:
        docs.append(CorpusDocument(item["id"], item["title"], item["section"],
                    "https://example.com/synthetic/" + item["id"], "public_summary",
                    item["text"], item["text"], None, None, None, None, None,
                    "synthetic fixture", "summary"))
    corpus = Corpus("synthetic-v1", hashlib.sha256(raw).hexdigest(), tuple(docs), {d.document_id: d for d in docs})
    retriever = Retriever(corpus)
    rows = []
    for case in data["cases"]:
        expected = set(case["required"])
        hits = retriever.search(case["query"], top_k=5)
        selected = {h.document.document_id for h in hits}
        # This oracle knows the labelled answer. It is an upper-bound diagnostic,
        # not an implementable model or an independently validated reviewer.
        oracle = selected & expected
        rows.append({"id": case["id"], "unsupported": case["unsupported"],
                     "expected": sorted(expected), "selected": sorted(selected),
                     "missing": sorted(expected - selected), "irrelevant": sorted(selected - expected),
                     "oracle_selected": sorted(oracle), "oracle_missing": sorted(expected - oracle)})
    return {"fixture_sha256": hashlib.sha256(raw).hexdigest(), "top_k": 5,
            "scope": "synthetic ranker hits, no evidence gate or model; oracle uses ground truth",
            "cases": rows}


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
