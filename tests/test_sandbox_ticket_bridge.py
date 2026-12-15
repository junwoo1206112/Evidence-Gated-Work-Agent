from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
import uvicorn

from app.config import Settings
from app.local_sandbox_demo import create_app as create_local_demo_app
from app.sandbox_ticket_service import create_app
from app.services.sandbox_ticket_bridge import SandboxTicketBridge, SandboxTicketError
from app.services.llm_proposal import ProposalResult
from conftest import CORPUS_PATH, SUFFICIENT_REQUEST, TEST_CONFLICT_KEY


class FakeWorkflow:
    def __init__(self):
        self.status = "APPROVED"
        self.hash = "a" * 64
        self.claims = [{"claim": "example", "citation": "doc-1"}]
        self.db = self
        self.revalidated = 0

    @contextmanager
    def read(self):
        yield None

    def _load_run(self, connection, run_id):
        return SimpleNamespace(status=self.status)

    def _load_plan(self, connection, run_id):
        return SimpleNamespace(plan_hash=self.hash)

    def _load_approval(self, connection, run_id):
        return SimpleNamespace(decision="approve")

    def _load_evidence(self, connection, run_id):
        return []

    def _revalidate_for_action(self, run, plan, evidence):
        self.revalidated += 1

    def _require_conflict_review(self, connection, run):
        pass

    def get_run(self, run_id):
        return {
            "run": {"run_id": run_id, "status": self.status},
            "approval": {"plan_hash": self.hash},
            "plan": {"plan_hash": self.hash},
            "llm": {"mode": "local_openai_compatible", "proposal": {"decision": "ACCEPTED", "provider": "local_openai_compatible", "model": "qwen2.5:3b", "proposal": {"claims": self.claims}}},
            "integrity_warning": None,
            "audit_chain": {"valid": True},
            "conflict_scope": {"status": "REVIEWED"},
        }


class Response:
    status = 201

    def __init__(self, value):
        self.raw = json.dumps(value).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self, count):
        return self.raw


class FakeOpener:
    def __init__(self):
        self.posts = 0
        self.fail_after_post = False
        self.ticket = {"ticket_id": "T-1"}

    def open(self, request, timeout):
        if request.get_method() == "POST":
            self.posts += 1
            if self.fail_after_post:
                raise urllib.error.URLError("timeout after server commit")
        return Response(self.ticket)


def test_ticket_requires_separate_approval_and_is_idempotent():
    workflow, opener = FakeWorkflow(), FakeOpener()
    bridge = SandboxTicketBridge(workflow, "http://127.0.0.1:9009", opener=opener)
    intent = bridge.prepare("run-12345678")
    with pytest.raises(SandboxTicketError):
        bridge.execute("run-12345678", "key-12345678")
    assert opener.posts == 0
    bridge.approve("run-12345678", intent["bound_hash"])
    assert bridge.execute("run-12345678", "key-12345678")["ticket_id"] == "T-1"
    assert bridge.execute("run-12345678", "key-12345678")["replayed"]
    assert opener.posts == 1


def test_ticket_approval_rejected_when_source_changes():
    workflow, opener = FakeWorkflow(), FakeOpener()
    bridge = SandboxTicketBridge(workflow, "http://127.0.0.1:9009", opener=opener)
    intent = bridge.prepare("run-12345678")
    bridge.approve("run-12345678", intent["bound_hash"])
    workflow.claims = [{"claim": "changed"}]
    with pytest.raises(SandboxTicketError, match="source changed"):
        bridge.execute("run-12345678", "key-12345678")
    assert opener.posts == 0


def test_uncertain_post_is_reconciled_without_second_post():
    opener = FakeOpener()
    opener.fail_after_post = True
    bridge = SandboxTicketBridge(FakeWorkflow(), "http://127.0.0.1:9009", opener=opener)
    intent = bridge.prepare("run-12345678")
    bridge.approve("run-12345678", intent["bound_hash"])
    with pytest.raises(SandboxTicketError, match="uncertain"):
        bridge.execute("run-12345678", "key-12345678")
    assert bridge.execute("run-12345678", "key-12345678")["reconciled"]
    assert opener.posts == 1


def test_rejects_non_loopback_endpoint():
    with pytest.raises(SandboxTicketError):
        SandboxTicketBridge(FakeWorkflow(), "https://example.com")


def test_sink_creates_one_ticket_per_key():
    client = TestClient(create_app())
    body = {
        "source_run_id": "run-12345678", "approved_plan_hash": "a" * 64,
        "model": "qwen2.5:3b", "title": "[합성] 테스트", "claims": [{"claim": "test"}],
        "idempotency_key": "key-12345678",
    }
    first = client.post("/tickets", json=body)
    second = client.post("/tickets", json=body)
    assert first.status_code == second.status_code == 201
    assert first.json()["ticket_id"] == second.json()["ticket_id"]
    assert client.get("/tickets/by-key/key-12345678").json()["ticket_id"] == first.json()["ticket_id"]
    changed = {**body, "claims": [{"claim": "different"}]}
    assert client.post("/tickets", json=changed).status_code == 409


def test_approved_bridge_reaches_separate_local_http_service():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.02)
        assert server.started
        bridge = SandboxTicketBridge(FakeWorkflow(), f"http://127.0.0.1:{port}")
        intent = bridge.prepare("run-12345678")
        bridge.approve("run-12345678", intent["bound_hash"])
        first = bridge.execute("run-12345678", "key-12345678")
        again = bridge.execute("run-12345678", "key-12345678")
        assert first["ticket_id"] == again["ticket_id"]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/tickets/{first['ticket_id']}", timeout=3) as response:
            assert json.load(response)["source_run_id"] == "run-12345678"
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_local_demo_routes_use_real_workflow_gate_and_separate_ticket_review(tmp_path):
    settings = Settings(db_path=tmp_path / "agent.db", corpus_path=CORPUS_PATH,
                        rate_limit_per_minute=0, conflict_anchor_key=TEST_CONFLICT_KEY,
                        llm_mode="local_openai_compatible", llm_base_url="http://127.0.0.1:11434/v1",
                        llm_model="fixture-model")
    app = create_local_demo_app(settings)
    opener = FakeOpener()
    app.state.ticket_bridge.opener = opener

    class FixtureProvider:
        provider_name = "local_openai_compatible"
        model = "fixture-model"

        def propose(self, request, evidence):
            claims = [{"text": item.excerpt, "evidence_ids": [item.document_id]} for item in evidence[:2]]
            return ProposalResult(self.provider_name, self.model, "ACCEPTED", None,
                                  {"summary": "fixture", "claims": claims, "caveats": []}, "a" * 64, "b" * 64)

    app.state.service.llm_provider = FixtureProvider()
    with TestClient(app) as client:
        created = client.post("/api/runs", json={"request": SUFFICIENT_REQUEST})
        assert created.status_code == 201
        run_id = created.json()["run"]["run_id"]
        assert client.post(f"/local-sandbox/{run_id}/prepare").status_code == 409
        proposed = client.post(f"/api/runs/{run_id}/llm-proposal")
        assert proposed.status_code == 200, proposed.text
        assert proposed.json()["llm"]["proposal"]["decision"] == "ACCEPTED"
        detail = proposed.json()
        items = [{"document_id": item, "status": "clear", "reason": "테스트 검토"}
                 for item in detail["conflict_scope"]["required_document_ids"]]
        reviewed = client.post(f"/api/runs/{run_id}/conflict-review", json={"items": items})
        assert reviewed.status_code == 200, reviewed.text
        approved = client.post(f"/api/runs/{run_id}/approval", json={"decision": "approve", "reason": "테스트 승인"})
        assert approved.status_code == 200, approved.text
        intent = client.post(f"/local-sandbox/{run_id}/prepare")
        assert intent.status_code == 200, intent.text
        assert client.post(f"/local-sandbox/{run_id}/execute", json={"idempotency_key": "ticket-key-0001"}).status_code == 409
        assert opener.posts == 0
        assert client.post(f"/local-sandbox/{run_id}/approve", json={"bound_hash": intent.json()["bound_hash"]}).status_code == 200
        first = client.post(f"/local-sandbox/{run_id}/execute", json={"idempotency_key": "ticket-key-0001"})
        again = client.post(f"/local-sandbox/{run_id}/execute", json={"idempotency_key": "ticket-key-0001"})
        assert first.status_code == again.status_code == 200
        assert first.json()["ticket_id"] == again.json()["ticket_id"]
        assert opener.posts == 1
