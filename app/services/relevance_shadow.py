"""Non-authoritative exact section-token diagnostics, never a gate decision.

This deliberately does not perform semantic interpretation. No returned value
may grant access to planning, approval, execution, or model calls.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
import re
from typing import Any

from app.services.retrieval import STOPWORDS, strip_particle
from app.textutil import normalize_text, words

RULE_VERSION = "section-token-shadow-v1"
_DIAGNOSTIC_TOKEN = re.compile(r"[가-힣]+|[a-zA-Z]+|[0-9]+(?:\.[0-9]+)?")


def diagnose(query: str, documents: Iterable[Any]) -> dict:
    """Report lexical observations; unrecognized terms remain visible.

    Document objects need document_id, section and source_url attributes.
    Shared URLs are counted separately from document records.
    """
    # Unlike ranking, diagnostics must not silently discard single-digit
    # amounts or single-syllable negations such as "못" or "안".
    normalized = normalize_text(query)
    tokens = _DIAGNOSTIC_TOKEN.findall(normalized)
    # Any unsupported characters/symbols, including non-Korean scripts and
    # comparison signs, are explicitly flagged instead of silently erased.
    remainder = _DIAGNOSTIC_TOKEN.sub("", normalized)
    incomplete = any(not char.isspace() for char in remainder)
    terms = []
    for token in tokens:
        token = token.lower()
        term = strip_particle(token)
        if term and term not in STOPWORDS and term not in terms:
            terms.append(term)
    recognized: set[str] = set()
    matches = []
    by_url: dict[str, list[str]] = defaultdict(list)
    for doc in documents:
        section_tokens = {strip_particle(token) for token in words(doc.section) if len(token) >= 2}
        matched = [term for term in terms if term in section_tokens]
        if matched:
            recognized.update(matched)
            matches.append({"document_id": doc.document_id, "matched_section_terms": matched})
            if doc.source_url:
                by_url[doc.source_url].append(doc.document_id)
    return {
        "rule_version": RULE_VERSION,
        "status": "NON_AUTHORITATIVE_DIAGNOSTIC",
        "tokenization_incomplete": incomplete,
        "document_matches": matches,
        "unrecognized_query_terms": [term for term in terms if term not in recognized],
        "shared_url_groups": [sorted(ids) for ids in by_url.values() if len(ids) > 1],
        "notice": "섹션 단어 일치만 표시합니다. 관련성·질문 전체 포괄·사실성이나 독립 출처를 보장하지 않습니다.",
    }
