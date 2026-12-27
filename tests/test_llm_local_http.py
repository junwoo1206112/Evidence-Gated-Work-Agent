"""Loopback integration tests: a fake HTTP server, not a real LLM."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import (
    CORPUS_PATH,
    INSUFFICIENT_REQUEST,
    SUFFICIENT_REQUEST,
    run_id_of,
)


@pytest.fixture
def local_provider():
    calls = []
    behavior = {"mode": "valid"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, data))
            mode = behavior["mode"]
            if mode == "error":
                self.send_response(503)
                self.end_headers()
                return
            evidence = json.loads(data["messages"][1]["content"])["evidence"][0]
            quote = evidence["excerpt"]
            claim = quote if mode in {"valid", "string_caveat"} else quote + " 999999 허위"
            content = {"summary": "검증되지 않은 모델 요약", "claims": [{"text": claim, "evidence_ids": [evidence["id"]]}], "caveats": "검토 필요" if mode == "string_caveat" else []}
            payload = json.dumps({"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", calls, behavior
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


@pytest.mark.parametrize("mode,decision", [("valid", "ACCEPTED"), ("string_caveat", "ACCEPTED"), ("invalid", "HOLD"), ("error", "UNAVAILABLE")])
def test_loopback_http_proposal_keeps_authority_boundary(tmp_path, local_provider, mode, decision):
    url, calls, behavior = local_provider
    behavior["mode"] = mode
    placeholder_secret = "local-test-placeholder"
    settings = Settings(db_path=tmp_path / "local.db", corpus_path=CORPUS_PATH, rate_limit_per_minute=0,
                        llm_mode="openai_compatible", llm_api_key=placeholder_secret, llm_base_url=url)
    with TestClient(create_app(settings)) as client:
        run_id = run_id_of(client.post("/api/runs", json={"request": SUFFICIENT_REQUEST, "demo_mode": "none"}))
        result = client.post(f"/api/runs/{run_id}/llm-proposal")
        assert result.status_code == 200
        body = result.json()
        assert body["llm"]["proposal"]["decision"] == decision
        assert body["run"]["status"] == "PENDING_APPROVAL"
        assert body["approval"] is None and body["executions"] == []
        assert calls[0][0] == "/v1/chat/completions"
        assert client.post(f"/api/runs/{run_id}/executions", json={"idempotency_key": "local-test-0001"}).status_code == 409
        if decision == "ACCEPTED":
            assert "검증되지 않은 모델 요약" not in json.dumps(body, ensure_ascii=False)


def test_insufficient_evidence_never_calls_loopback_provider(tmp_path, local_provider):
    url, calls, _ = local_provider
    placeholder_secret = "local-test-placeholder"
    settings = Settings(db_path=tmp_path / "local.db", corpus_path=CORPUS_PATH, rate_limit_per_minute=0,
                        llm_mode="openai_compatible", llm_api_key=placeholder_secret, llm_base_url=url)
    with TestClient(create_app(settings)) as client:
        run_id = run_id_of(client.post("/api/runs", json={"request": INSUFFICIENT_REQUEST, "demo_mode": "none"}))
        assert client.post(f"/api/runs/{run_id}/llm-proposal").status_code == 409
        assert not calls
