"""Non-authoritative literal sentence candidates; never an evidence gate."""
from __future__ import annotations

import itertools
import re

from app.services.retrieval import Retriever, strip_particle
from app.textutil import words

VERSION = "literal-sentence-window-v1"
BOUNDARY = re.compile(r"(?<=[.!?。])\s+")


def select(query: str, text: str, limit: int = 3) -> list[dict]:
    """Return original text ranges ranked by exact words, without splitting numbers.

    No semantic, negation, contradiction, completeness, or context guarantee.
    Do not use results to grant approval or remove conflict checks.
    """
    if not isinstance(limit, int) or not 1 <= limit <= 10:
        raise ValueError("limit must be 1..10")
    terms = set(Retriever.query_terms(query))
    boundaries = [0] + [m.end() for m in BOUNDARY.finditer(text)] + [len(text)]
    candidates = []
    for start, end in itertools.pairwise(boundaries):
        fragment = text[start:end].strip()
        if not fragment:
            continue
        actual_start = text.find(fragment, start, end)
        token_set = {strip_particle(w) for w in words(fragment)}
        score = len(terms & token_set)
        if score:
            candidates.append({"start": actual_start, "end": actual_start + len(fragment), "score": score})
    return sorted(candidates, key=lambda x: (-x["score"], x["start"]))[:limit]
