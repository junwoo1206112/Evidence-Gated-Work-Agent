"""Classify the 23 English-PDF retrieval misses into preregistered failure types.

Runs BEFORE any retrieval change is implemented, so the taxonomy cannot be
fitted to the after-results. Types (registered 2026-12-28):

  T1 tokenizer (영어 형태소·단어 경계 미지원): a plain English word matcher
     (word-boundary, English stopwords, no suffix folding) ranks the gold page
     within the document's top 10 -> the signal is recoverable at page
     granularity by word-level lexical handling.
  T2 page dilution (페이지 단일 레코드 희석): the whole page does not reach the
     document's top 10 under plain English matching, but a sliding 200-word
     window inside the gold page reaches the document's top 10 windows ->
     sub-page chunking is required; a tokenizer-only change will not fix it.
  T3 vocabulary mismatch (어휘 불일치): neither the gold page nor its windows
     carry the question's content words -> lexical methods cannot fix it
     without synonym/query expansion.

This script measures retrieval failure modes only. It never measures answer or
approval accuracy, and it does not change production code.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.evaluate_financebench_original_pdf import (
    MANIFEST,
    PRIVATE_CACHE,
    evaluate,
    fetch_verified,
)

# Frozen English function-word list (locked 2026-12-28). Content words are kept.
ENGLISH_STOPWORDS = frozenset(
    ["a", "an", "the", "and", "or", "but", "if", "then", "than", "that", "this", "these", "those", "of", "to", "in", "on", "at", "by", "for", "with", "without", "from", "into", "over", "under", "is", "are", "was", "were", "be", "been", "being", "do", "does", "did", "doing", "have", "has", "had", "having", "will", "would", "shall", "should", "can", "could", "may", "might", "must", "it", "its", "as", "not", "no", "nor", "so", "such", "only", "own", "same", "too", "very", "just", "also", "more", "most", "other", "some", "any", "each", "few", "both", "all", "what", "which", "who", "whom", "whose", "when", "where", "why", "how", "there", "here", "i", "we", "you", "he", "she", "they", "them", "his", "her", "our", "your", "their", "me", "us", "s", "t", "d", "ll", "re", "ve", "m"]
)

_WORD = re.compile(r"[a-z0-9]+")
WINDOW = 200
STRIDE = 100


def english_words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def content_words(text: str) -> list[str]:
    return [word for word in english_words(text) if len(word) >= 3 and word not in ENGLISH_STOPWORDS]


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class UnitIndex:
    """IDF index over scoring units (pages or windows) of one document."""

    def __init__(self, units: list[set[str]]) -> None:
        self._term_units: dict[str, set[int]] = {}
        for number, terms in enumerate(units):
            for term in terms:
                self._term_units.setdefault(term, set()).add(number)
        self._total = len(units)

    def coverage(self, terms: list[str], number: int) -> float:
        if not terms:
            return 0.0
        weights = {}
        for term in terms:
            df = len(self._term_units.get(term, ()))
            weights[term] = math.log(1 + (self._total - df + 0.5) / (df + 0.5))
        total = sum(weights.values()) or 1.0
        matched = sum(weights[term] for term in terms if number in self._term_units.get(term, ()))
        return matched / total

    def rank(self, terms: list[str], number: int) -> int:
        candidates = sorted(
            {unit for term in terms for unit in self._term_units.get(term, ())}
        )
        scores = [(round(self.coverage(terms, unit), 6), unit) for unit in candidates]
        scores.sort(key=lambda item: (-item[0], item[1]))
        for rank, (_, unit) in enumerate(scores, start=1):
            if unit == number:
                return rank
        return -1


def page_windows(words: list[str]) -> list[list[str]]:
    if not words:
        return []
    if len(words) <= WINDOW:
        return [words]
    result = []
    for start in range(0, len(words) - WINDOW + 1, STRIDE):
        result.append(words[start : start + WINDOW])
    if (len(words) - WINDOW) % STRIDE:
        result.append(words[-WINDOW:])
    return result


def classify() -> dict:
    base = evaluate(MANIFEST, PRIVATE_CACHE, offline=False)
    manifest = json.loads(MANIFEST.read_bytes())
    raw = fetch_verified(
        f"https://raw.githubusercontent.com/patronus-ai/financebench/{manifest['source_commit']}/data/financebench_open_source.jsonl",
        manifest["dataset_jsonl_sha256"],
        PRIVATE_CACHE / "financebench_open_source.jsonl",
        offline=True,
    )
    questions = {
        row["financebench_id"]: row["question"]
        for row in (json.loads(line) for line in raw.splitlines() if line)
    }

    from pypdf import PdfReader

    pages: dict[str, list[str]] = {}
    for source in manifest["documents"]:
        name = source["doc_name"]
        reader = PdfReader(PRIVATE_CACHE / f"{name}.pdf")
        pages[name] = [page.extract_text() or "" for page in reader.pages]

    cases = []
    for case in base["cases"]:
        if any(rank is not None for rank in case["gold_page_ranks_top10"]):
            continue  # production hit; the taxonomy covers misses only
        question = questions[case["financebench_id"]]
        terms = content_words(question)
        doc_pages = pages[case["doc_name"]]
        page_index = UnitIndex([set(content_words(text)) for text in doc_pages])
        page_ranks = [page_index.rank(terms, gold) for gold in case["gold_pages"]]

        windows: list[tuple[int, list[str]]] = []  # (origin page number, window words)
        for number, text in enumerate(doc_pages):
            for chunk in page_windows(content_words(text)):
                windows.append((number, chunk))
        window_index = UnitIndex([set(chunk) for _, chunk in windows])
        gold_window_ranks = [
            window_index.rank(terms, unit)
            for unit, (origin, _) in enumerate(windows)
            if origin in case["gold_pages"]
        ]

        best_page_rank = min((rank for rank in page_ranks if rank > 0), default=-1)
        best_window_rank = min((rank for rank in gold_window_ranks if rank > 0), default=-1)
        gold_coverage = max(
            (
                sum(1 for term in terms if term in set(content_words(doc_pages[gold]))) / max(1, len(terms))
                for gold in case["gold_pages"]
            ),
            default=0.0,
        )
        if 0 < best_page_rank <= 10:
            failure_type = "T1-tokenizer"
        elif 0 < best_window_rank <= 10:
            failure_type = "T2-page-dilution"
        else:
            failure_type = "T3-vocabulary-mismatch"
        cases.append(
            {
                "financebench_id": case["financebench_id"],
                "doc_name": case["doc_name"],
                "gold_pages": case["gold_pages"],
                "question_content_words": len(terms),
                "plain_english_gold_page_ranks_in_doc": page_ranks,
                "plain_english_gold_window_ranks_in_doc": best_window_rank,
                "question_terms_on_gold_page": round(gold_coverage, 3),
                "failure_type": failure_type,
            }
        )
    counts: dict[str, int] = {}
    for case in cases:
        counts[case["failure_type"]] = counts.get(case["failure_type"], 0) + 1
    return {
        "registered": "2026-12-28-before-any-retrieval-change",
        "scope": "failure taxonomy of the 23 English-PDF misses; retrieval only; not answer or approval accuracy",
        "english_stopwords_sha256": sha256_text(" ".join(sorted(ENGLISH_STOPWORDS))),
        "window_words": WINDOW,
        "window_stride": STRIDE,
        "misses": len(cases),
        "counts": counts,
        "prediction": "an English word-level lexical candidate (stopwords + word-boundary matching) should recover T1 cases only at page granularity; T2 requires sub-page chunking (separate experiment); T3 is out of lexical reach",
        "cases": cases,
    }


if __name__ == "__main__":
    print(json.dumps(classify(), ensure_ascii=False, indent=2))
