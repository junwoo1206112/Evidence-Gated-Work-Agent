from dataclasses import replace
import json

from app.services.evidence_context import build_context
from tests.conftest import create_run


def test_api_exposes_snapshot_context_and_location(client):
    body = create_run(client).json()
    item = next(x for x in body["evidence"] if x["context"]["status"] == "AVAILABLE")
    ctx = item["context"]
    assert ctx["scope"] == "corpus_snapshot"
    assert ctx["text"][ctx["start"]:ctx["end"]] == item["excerpt"]
    assert ctx["as_of"] == body["run"]["as_of"]
    assert "외부 원문" in ctx["notice"]


def test_previous_condition_visible_and_ambiguity_requires_review(client, service):
    body = create_run(client).json()
    with service.db.read() as connection:
        record = service._load_evidence(connection, body["run"]["run_id"])[0]
    original = service.corpus.by_id[record.document_id]
    excerpt = "환불은 불가능합니다."
    doc = replace(original, excerpt=excerpt, content="할인 상품에만 적용됩니다. " + excerpt)
    corpus = replace(service.corpus, by_id={doc.document_id: doc})
    record = replace(record, excerpt=excerpt, snapshot_json=json.dumps(doc.snapshot(), ensure_ascii=False))
    context = build_context(record, corpus, corpus.sha256, "2026-12-07")
    assert context["status"] == "AVAILABLE"
    assert "할인 상품에만 적용됩니다." in context["text"]
    assert context["text"][context["start"]:context["end"]] == excerpt
    repeated = replace(doc, content=doc.content + " " + excerpt)
    repeated_corpus = replace(corpus, by_id={doc.document_id: repeated})
    repeated_record = replace(record, snapshot_json=json.dumps(repeated.snapshot(), ensure_ascii=False))
    assert build_context(repeated_record, repeated_corpus, corpus.sha256, "2026-12-07")["reason"] == "excerpt_ambiguous"


def test_changed_corpus_or_tampered_snapshot_never_displays_context(client, service):
    body = create_run(client).json()
    with service.db.read() as connection:
        record = service._load_evidence(connection, body["run"]["run_id"])[0]
    assert build_context(record, service.corpus, "changed", "2026-12-07")["reason"] == "corpus_changed"
    snapshot = json.loads(record.snapshot_json)
    snapshot["content"] += " 변조"
    changed = replace(record, snapshot_json=json.dumps(snapshot, ensure_ascii=False))
    assert build_context(changed, service.corpus, service.corpus.sha256, "2026-12-07")["reason"] == "snapshot_mismatch"


def test_unicode_offsets_are_python_codepoints(client, service):
    body = create_run(client).json()
    with service.db.read() as connection:
        record = service._load_evidence(connection, body["run"]["run_id"])[0]
    original = service.corpus.by_id[record.document_id]
    doc = replace(original, excerpt="조건을 확인합니다.", content="😀 사전 안내. 조건을 확인합니다.")
    corpus = replace(service.corpus, by_id={doc.document_id: doc})
    record = replace(record, excerpt=doc.excerpt, snapshot_json=json.dumps(doc.snapshot(), ensure_ascii=False))
    result = build_context(record, corpus, corpus.sha256, "2026-12-07")
    assert result["start"] == len("😀 사전 안내. ")
