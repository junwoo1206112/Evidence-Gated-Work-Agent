"""Non-authoritative two-reviewer span agreement diagnostics.

Agreement and surface coverage are not semantic correctness, independence,
or permission to call a model, approve or execute.
"""
from dataclasses import dataclass
from hashlib import sha256

VERSION = "span-review-shadow-v1"


@dataclass(frozen=True)
class SpanReview:
    start: int
    end: int
    document_ids: tuple[str, ...]


@dataclass(frozen=True)
class Reviewer:
    reviewer_id: str
    spans: tuple[SpanReview, ...]


def assess(query: str, reviewers: tuple[Reviewer, ...], available_ids: frozenset[str]) -> dict:
    """Check exact contiguous coverage and matching evidence annotations.

    Reviewer identifiers alone cannot prove independent assessment. Only offsets
    are returned; input text is not copied into the result.
    """
    reasons: set[str] = set()
    normalized = []
    if not isinstance(query, str) or not query.strip():
        return {"version": VERSION, "status": "HOLD", "reasons": ["empty_query"]}
    if len(reviewers) != 2 or len({r.reviewer_id for r in reviewers}) != 2 or any(not r.reviewer_id.strip() for r in reviewers):
        reasons.add("two_distinct_reviewers_required")
    for review in reviewers:
        last = 0
        rows = []
        for span in review.spans:
            if (type(span.start) is not int or type(span.end) is not int or
                    span.start != last or span.end <= span.start or span.end > len(query)):
                reasons.add("incomplete_or_invalid_span")
            if not span.document_ids or len(set(span.document_ids)) != len(span.document_ids) or not set(span.document_ids).issubset(available_ids):
                reasons.add("missing_or_invalid_evidence")
            rows.append((span.start, span.end, tuple(sorted(span.document_ids))))
            last = span.end
        if not review.spans or last != len(query):
            reasons.add("incomplete_or_invalid_span")
        normalized.append(tuple(rows))
    if len(normalized) == 2 and normalized[0] != normalized[1]:
        reasons.add("reviewer_disagreement")
    return {"version": VERSION, "status": "HOLD" if reasons else "REVIEW_CANDIDATE",
            "reasons": sorted(reasons), "query_sha256": sha256(query.encode("utf-8")).hexdigest(),
            "notice": "비권한 진단: 두 검토자의 일치와 문자 범위는 독립성·의미·사실성·승인을 보장하지 않습니다."}
