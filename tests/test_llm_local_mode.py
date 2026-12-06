"""Network confinement tests; fake loopback server, not model inference."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from app.config import Settings
from app.services.llm_proposal import build_provider, local_endpoint_valid
from tests.conftest import CORPUS_PATH


@pytest.mark.parametrize("url", [
    "https://api.openai.com/v1", "http://localhost:11434/v1", "http://192.168.1.2:11434/v1",
    "http://127.0.0.1.evil.example:11434/v1", "http://127.0.0.1:11434/v1?x=1",
    "http://user@127.0.0.1:11434/v1", "http://127.0.0.1:11434/other", "http://127.0.0.1/v1",
])
def test_local_mode_refuses_non_loopback_and_invalid_urls(tmp_path, url):
    assert not local_endpoint_valid(url)
    settings = Settings(db_path=tmp_path / "x.db", corpus_path=CORPUS_PATH,
                        llm_mode="local_openai_compatible", llm_base_url=url)
    result = build_provider(settings).propose("test", [])
    assert (result.decision, result.hold_reason) == ("UNAVAILABLE", "invalid_local_endpoint")


def test_local_mode_disables_proxy_redirect_and_auth(tmp_path, monkeypatch):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            calls.append((self.path, self.headers.get("Authorization")))
            self.send_response(307)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/redirected")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
        monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
        monkeypatch.setenv("NO_PROXY", "")
        monkeypatch.setenv("no_proxy", "")
        settings = Settings(db_path=tmp_path / "x.db", corpus_path=CORPUS_PATH,
            llm_mode="local_openai_compatible", llm_base_url=f"http://127.0.0.1:{server.server_port}/v1")
        result = build_provider(settings).propose("test", [])
        assert (result.decision, result.hold_reason) == ("UNAVAILABLE", "provider_unavailable")
        assert calls == [("/v1/chat/completions", None)]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_disabled_mode_remains_default(tmp_path):
    settings = Settings(db_path=tmp_path / "x.db", corpus_path=CORPUS_PATH)
    assert build_provider(settings).propose("test", []).hold_reason == "llm_disabled"
