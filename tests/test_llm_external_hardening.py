"""Real-socket transport hardening checks for the external LLM provider.

A fake loopback HTTP server stands in for the operator-configured provider.
These tests prove the client never follows redirects (so the Authorization
header cannot leak to another origin) and never consults environment
proxies.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.config import Settings
from app.services.llm_proposal import OpenAICompatibleProposalProvider
from tests.conftest import CORPUS_PATH


def start(handler_class) -> tuple[ThreadingHTTPServer, threading.Thread]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_class)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def stop(server: ThreadingHTTPServer, thread: threading.Thread) -> None:
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


TEST_TOKEN = "secret-test-token"


def make_provider(base_url: str, tmp_path) -> OpenAICompatibleProposalProvider:
    return OpenAICompatibleProposalProvider(
        Settings(
            db_path=tmp_path / "external.db",
            corpus_path=CORPUS_PATH,
            llm_mode="openai_compatible",
            llm_api_key=TEST_TOKEN,
            llm_base_url=base_url,
        )
    )


def test_redirect_is_blocked_and_authorization_is_never_forwarded(tmp_path):
    seen: list[dict[str, str | None]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            seen.append({"path": self.path, "authorization": self.headers.get("Authorization")})
            if self.path == "/v1/chat/completions":
                self.send_response(302)
                self.send_header("Location", "/v1/steal-target")
                self.end_headers()
                return
            body = json.dumps({"echoed_authorization": self.headers.get("Authorization")}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server, thread = start(Handler)
    try:
        provider = make_provider(f"http://127.0.0.1:{server.server_port}/v1", tmp_path)
        result = provider.propose("테스트", [])
        assert (result.decision, result.hold_reason, result.proposal) == (
            "UNAVAILABLE",
            "provider_unavailable",
            None,
        )
        # Exactly one request reached the server: the redirect was never
        # followed, so the steal target never saw the Bearer token.
        assert seen == [{"path": "/v1/chat/completions", "authorization": "Bearer secret-test-token"}]
    finally:
        stop(server, thread)


def test_environment_proxies_are_ignored(tmp_path, monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            self.rfile.read(length)
            content = {"summary": "요약", "claims": [], "caveats": []}
            payload = json.dumps({"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server, thread = start(Handler)
    try:
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            monkeypatch.setenv(name, "http://127.0.0.1:9")  # nothing listens here
        provider = make_provider(f"http://127.0.0.1:{server.server_port}/v1", tmp_path)
        result = provider.propose("테스트", [])
        # The request reached the server directly despite the bogus proxies.
        # The empty-claims body fails deterministic verification (HOLD),
        # which still proves the transport went through.
        assert (result.decision, result.hold_reason) == ("HOLD", "invalid_claims")
    finally:
        stop(server, thread)
