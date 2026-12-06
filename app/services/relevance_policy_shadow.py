"""Experimental human-annotated relevance review; never an authorization gate.

Annotations are assertions supplied by a reviewer, not verified facts. This
module neither parses natural language nor proves an excerpt is true or relevant.
"""
from dataclasses import dataclass
from typing import Literal

VERSION = "reviewed-topic-shadow-v1"
Verdict = Literal["direct", "indirect", "unknown"]


@dataclass(frozen=True)
class EvidenceReview:
    document_id: str
    topic_id: str
    verdict: Verdict


def assess(required_topics: list[str], evidence: list[EvidenceReview], *,
           decomposition_complete: bool = False) -> dict:
    """Summarize an explicitly reviewed topic map, conservatively.

    Only a human's explicit completeness assertion permits a candidate result.
    Unknown, duplicate, inconsistent, or indirect annotations stay on HOLD.
    This result must not be consumed by the real workflow or LLM provider.
    """
    topics = list(required_topics)
    invalid = (not topics or any(not isinstance(t, str) or not t.strip() for t in topics)
               or len(set(topics)) != len(topics))
    seen = set()
    direct = set()
    reasons = []
    for item in evidence:
        key = (item.document_id, item.topic_id)
        if (not isinstance(item.document_id, str) or not item.document_id.strip()
                or item.topic_id not in topics or item.verdict not in ("direct", "indirect", "unknown")
                or key in seen):
            invalid = True
        seen.add(key)
        if item.verdict == "direct":
            direct.add(item.topic_id)
        else:
            reasons.append("non_direct_evidence")
    if invalid:
        reasons.append("invalid_annotations")
    if decomposition_complete is not True:
        reasons.append("decomposition_unconfirmed")
    uncovered = [topic for topic in topics if topic not in direct]
    if uncovered:
        reasons.append("uncovered_topics")
    return {"version": VERSION, "status": "HOLD" if reasons else "REVIEW_CANDIDATE",
            "uncovered_topics": uncovered, "reasons": sorted(set(reasons)),
            "notice": "비권한 검토 결과: 관련성·진실성·문맥·출처 독립성을 보증하거나 승인을 허용하지 않습니다."}
