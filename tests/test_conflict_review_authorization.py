from dataclasses import replace

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import approve, create_run, execute


def test_review_required_before_approval_and_execution(settings):
    app = create_app(replace(settings, conflict_anchor_key="test-secret-" + "x" * 40))
    with TestClient(app) as client:
        data = create_run(client).json()
        rid = data["run"]["run_id"]
        ids = data["conflict_scope"]["required_document_ids"]
        assert approve(client, rid).json()["error"]["code"] == "E_CONFLICT_REVIEW_REQUIRED"
        entries = [{"document_id": d, "status": "clear", "reason": "원문과 적용 범위 확인"} for d in ids]
        if entries:
            incomplete = [dict(item) for item in entries]
            incomplete[0]["status"] = "uncertain"
            assert client.post(f"/api/runs/{rid}/conflict-review", json={"items": incomplete}).json()["conflict_scope"]["status"] == "UNKNOWN"
            assert approve(client, rid).status_code == 409
        result = client.post(f"/api/runs/{rid}/conflict-review", json={"items": entries})
        assert result.json()["conflict_scope"]["status"] == "REVIEWED"
        assert approve(client, rid).status_code == 200
        with app.state.service.db.transaction() as db:
            db.execute("DELETE FROM conflict_reviews WHERE run_id=?", (rid,))
        assert execute(client, rid).json()["error"]["code"] == "E_CONFLICT_REVIEW_REQUIRED"


def test_missing_key_and_legacy_fail_closed(settings):
    app = create_app(replace(settings, conflict_anchor_key=None))
    with TestClient(app) as client:
        data = create_run(client).json()
        rid = data["run"]["run_id"]
        assert data["conflict_scope"]["reason"] == "anchor_unavailable_or_invalid"
        assert approve(client, rid).status_code == 409


def test_missing_start_date_is_incomplete_metadata():
    import json

    from app.services.conflict_manifest import capture
    from app.services.corpus import CorpusDocument
    doc = CorpusDocument("d", "title", "section", "https://example.com", "public_summary", "text", "text", "key", "scope", "value", None, None, "", "")
    raw, _ = capture("q", [], [doc], as_of="2026-01-01", corpus_hash="hash", config_hash="config", scan_floor=0.3)
    assert json.loads(raw)["missing_metadata"] == ["d"]


def test_legacy_run_without_manifest_is_not_approved(settings):
    app = create_app(replace(settings, conflict_anchor_key="test-secret-" + "x" * 40))
    with TestClient(app) as client:
        rid = create_run(client).json()["run"]["run_id"]
        with app.state.service.db.transaction() as db:
            db.execute("DELETE FROM retrieval_manifests WHERE run_id=?", (rid,))
        assert approve(client, rid).status_code == 409


def test_review_tampering_cannot_be_used_to_approve(settings):
    app = create_app(replace(settings, conflict_anchor_key="test-secret-" + "x" * 40))
    with TestClient(app) as client:
        data = create_run(client).json()
        rid = data["run"]["run_id"]
        entries = [{"document_id": d, "status": "clear", "reason": "원문 확인"} for d in data["conflict_scope"]["required_document_ids"]]
        assert client.post(f"/api/runs/{rid}/conflict-review", json={"items": entries}).status_code == 200
        with app.state.service.db.transaction() as db:
            db.execute("UPDATE conflict_reviews SET review_json=? WHERE run_id=?", ("[]", rid))
        assert approve(client, rid).json()["error"]["code"] == "E_CONFLICT_REVIEW_REQUIRED"


def test_retry_is_blocked_when_date_changes_during_first_attempt(settings, monkeypatch):
    from datetime import timedelta
    settings = replace(settings, conflict_anchor_key="test-secret-" + "x" * 40)
    app = create_app(settings)
    service = app.state.service
    with TestClient(app) as client:
        data = create_run(client, demo_mode="fail_once").json()
        rid = data["run"]["run_id"]
        entries = [{"document_id": d, "status": "clear", "reason": "원문 확인"} for d in data["conflict_scope"]["required_document_ids"]]
        assert client.post(f"/api/runs/{rid}/conflict-review", json={"items": entries}).status_code == 200
        assert approve(client, rid).status_code == 200
        original = service._attempt
        def change_date(*args, **kwargs):
            result = original(*args, **kwargs)
            service.settings = replace(service.settings, clock=lambda: settings.now() + timedelta(days=1))
            return result
        monkeypatch.setattr(service, "_attempt", change_date)
        result = execute(client, rid).json()
        assert result["run"]["status"] == "FAILED"
        assert len(result["executions"]) == 1
        assert any(e["event_type"] == "RETRY_BLOCKED" for e in result["audit"])
