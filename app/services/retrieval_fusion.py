"""Research-only fixed English rank-fusion candidate; product path is unchanged.

The rule was preregistered before running the 26-question development gate.
It does not inspect question IDs or gold evidence pages.
"""

from __future__ import annotations

from dataclasses import replace

from app.services.corpus import Corpus
from app.services.retrieval import RetrievalHit, Retriever


def fuse_ranked_hits(
    baseline: list[RetrievalHit], morphology: list[RetrievalHit], top_k: int = 10,
) -> list[RetrievalHit]:
    """Score each page by 0.7/base-rank + 0.3/morph-rank, missing rank=0."""
    if top_k < 1:
        raise ValueError("top_k must be positive")
    hits: dict[str, RetrievalHit] = {}
    scores: dict[str, float] = {}
    base_ranks: dict[str, int] = {}
    for weight, ranked in ((0.7, baseline[:10]), (0.3, morphology[:10])):
        for rank, hit in enumerate(ranked, 1):
            key = hit.document.document_id
            hits.setdefault(key, hit)
            scores[key] = scores.get(key, 0.0) + weight / rank
            if weight == 0.7:
                base_ranks[key] = rank
    ordered = sorted(hits, key=lambda key: (-scores[key], base_ranks.get(key, 11), key))
    return [replace(hits[key], score=round(scores[key], 8)) for key in ordered[: min(top_k, 10)]]


class EnglishRankFusionRetriever:
    """Opt-in experiment wrapper around the existing unchanged retrievers."""

    def __init__(self, corpus: Corpus) -> None:
        self._baseline = Retriever(corpus)
        self._morphology = Retriever(corpus, english_lexical=True, english_morphology=True)

    def search(self, query: str, top_k: int = 10) -> list[RetrievalHit]:
        return fuse_ranked_hits(
            self._baseline.search(query, top_k=10),
            self._morphology.search(query, top_k=10),
            top_k=top_k,
        )
