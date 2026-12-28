"""Route-layer tests for the local sandbox demo.

The demo app guards every route with a real-loopback check, so these tests
drive it through an actual uvicorn socket on 127.0.0.1 instead of an ASGI
test client (whose synthetic host is deliberately not allowed anymore).
"""
from __future__ import annotations

import json
import socket
import threading
import time
import unittest.mock
import urllib.error
import urllib.request

import uvicorn

from app.config import Settings
from app.local_sandbox_demo import create_app as create_demo_app
from tests.conftest import CORPUS_PATH, SUFFICIENT_REQUEST, TEST_CONFLICT_KEY


def start_demo_server(tmp_path) -> tuple[uvicorn.Server, threading.Thread, int]:
    settings = Settings(
        db_path=tmp_path / "demo.db",
        corpus_path=CORPUS_PATH,
        rate_limit_per_minute=0,
        conflict_anchor_key=TEST_CONFLICT_KEY,
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with unittest.mock.patch("app.main.Settings.from_env", return_value=settings):
        app = create_demo_app()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(150):
        if server.started:
            break
        time.sleep(0.02)
    assert server.started
    return server, thread, port


def post(port: int, path: str, payload: dict | None = None):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def stop(server: uvicorn.Server, thread: threading.Thread) -> None:
    server.should_exit = True
    thread.join(timeout=5)


def test_prepare_on_missing_run_is_404(tmp_path):
    server, thread, port = start_demo_server(tmp_path)
    try:
        status, body = post(port, "/local-sandbox/run_does_not_exist0/prepare")
        assert status == 404
        assert body["error"]["code"] == "E_NOT_FOUND"
    finally:
        stop(server, thread)


def test_prepare_on_unapproved_run_maps_to_409(tmp_path):
    server, thread, port = start_demo_server(tmp_path)
    try:
        status, created = post(port, "/api/runs", {"request": SUFFICIENT_REQUEST, "demo_mode": "none"})
        assert status == 201
        run_id = created["run"]["run_id"]
        # PENDING_APPROVAL, not APPROVED: the bridge must refuse with a 409
        # and must not post anything to the ticket sink.
        status, body = post(port, f"/local-sandbox/{run_id}/prepare", {})
        assert status == 409
        assert "approval" in body["detail"]
    finally:
        stop(server, thread)


def test_approve_with_unknown_bound_hash_is_409(tmp_path):
    server, thread, port = start_demo_server(tmp_path)
    try:
        status, created = post(port, "/api/runs", {"request": SUFFICIENT_REQUEST, "demo_mode": "none"})
        run_id = created["run"]["run_id"]
        status, body = post(
            port,
            f"/local-sandbox/{run_id}/approve",
            {"bound_hash": "a" * 64},
        )
        assert status == 409
        assert body["detail"]
    finally:
        stop(server, thread)
