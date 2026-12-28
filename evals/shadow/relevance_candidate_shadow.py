"""Experimental exclusion-only lexical filter; not a relevance or safety gate."""
from __future__ import annotations

from app.services.retrieval import STOPWORDS, strip_particle
from app.textutil import words

VERSION = "section-all-terms-shadow-v1"


def section_terms(text: str) -> set[str]:
    return {term for token in words(text) if len(token) >= 2
            if len(term := strip_particle(token)) >= 2 and term not in STOPWORDS}


def select(query: str, hits: list) -> list:
    """Filter existing hits only. Exact terms do not establish relevance.

    Caller must not use the output as authorization or as evidence validity.
    This can drop relevant documents and miss unsupported query components.
    """
    query_terms = section_terms(query)
    return [hit for hit in hits if (terms := section_terms(hit.document.section))
            and terms.issubset(query_terms)]
