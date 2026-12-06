"""Contract checks for the opt-in local evaluation harness."""
import json
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from scripts.evaluate_local_new_queries import evaluate


@pytest.mark.parametrize("url", ["https://api.openai.com/v1", "http://localhost:11434/v1", "http://192.168.0.2:11434/v1"])
def test_evaluation_rejects_non_literal_loopback_before_any_request(url):
    with pytest.raises(ValueError, match="loopback"):
        evaluate("unused", url, 1)


def test_new_queries_do_not_repeat_original_smoke_requests():
    from scripts.local_model_smoke import CASES

    path = Path(__file__).resolve().parents[1] / "evals/local_model_new_queries.json"
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    assert len({case["id"] for case in cases}) == len(cases)
    assert not ({case["request"] for case in cases} & {case[1] for case in CASES})


def test_model_lookup_does_not_follow_redirect():
    targets = []

    class Target(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            targets.append(self.path)
            self.send_response(200)
            self.end_headers()

    target = ThreadingHTTPServer(("127.0.0.1", 0), Target)

    class Redirect(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{target.server_port}/redirected")
            self.end_headers()

    source = ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in (source, target)]
    for thread in threads: thread.start()
    try:
        with pytest.raises(urllib.error.HTTPError):
            evaluate("unused", f"http://127.0.0.1:{source.server_port}/v1", 1)
        assert targets == []
    finally:
        for server in (source, target): server.shutdown(); server.server_close()
        for thread in threads: thread.join(timeout=3)
