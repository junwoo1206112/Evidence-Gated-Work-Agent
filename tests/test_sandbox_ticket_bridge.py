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
import uvicorn
from fastapi.testclient import TestClient

from app.sandbox_ticket_service import create_app
from app.services.sandbox_ticket_bridge import SandboxTicketBridge, SandboxTicketError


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
            "llm": {"proposal": {"decision": "ACCEPTED", "model": "qwen2.5:3b", "proposal": {"claims": self.claims}}},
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
    # TestClient's synthetic host must be injected explicitly; the shipped
    # allowlist contains loopback only.
    client = TestClient(create_app(allowed_hosts={"testclient"}))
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
