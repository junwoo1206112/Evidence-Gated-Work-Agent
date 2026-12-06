"""Present verified corpus-snapshot context without claiming source-page offsets."""
from __future__ import annotations

import json


def build_context(record, corpus, run_corpus_sha256: str, as_of: str) -> dict:
    unavailable = {"status": "REVIEW_REQUIRED", "scope": "corpus_snapshot", "text": None,
                   "start": None, "end": None, "as_of": as_of,
                   "notice": "저장된 요약의 위치를 확인할 수 없습니다. 출처 원문을 직접 확인하세요."}
    if run_corpus_sha256 != corpus.sha256:
        return {**unavailable, "reason": "corpus_changed"}
    document = corpus.by_id.get(record.document_id)
    if document is None:
        return {**unavailable, "reason": "document_missing"}
    try:
        snapshot = json.loads(record.snapshot_json)
    except (TypeError, ValueError):
        return {**unavailable, "reason": "snapshot_invalid"}
    if (not isinstance(snapshot, dict) or snapshot != document.snapshot()
            or record.excerpt != document.excerpt or record.source_url != document.source_url
            or record.title != document.title or record.section != document.section
            or record.source_tier != document.source_tier):
        return {**unavailable, "reason": "snapshot_mismatch"}
    text, excerpt = snapshot.get("content"), record.excerpt
    if not isinstance(text, str) or not excerpt:
        return {**unavailable, "reason": "content_missing"}
    start = text.find(excerpt)
    if start < 0:
        return {**unavailable, "reason": "excerpt_missing"}
    if text.find(excerpt, start + 1) >= 0:
        return {**unavailable, "reason": "excerpt_ambiguous"}
    return {"status": "AVAILABLE", "scope": "corpus_snapshot", "text": text,
            "start": start, "end": start + len(excerpt), "as_of": as_of, "reason": None,
            "notice": "프로젝트에 저장된 요약의 위치입니다. 외부 원문 위치나 전체 문맥을 보장하지 않습니다."}
