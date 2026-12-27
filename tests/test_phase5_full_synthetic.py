import io
import json

from app.services.llm_proposal import ProposalResult
from scripts import evaluate_phase5_full_synthetic as script


def test_isolated_flow_distinguishes_provider_error_from_success(monkeypatch):
    class Opener:
        def open(self, url, timeout):
            assert url == "http://127.0.0.1:11434/api/tags"
            return io.BytesIO(json.dumps({"models": [{"name": "qwen2.5:3b", "digest": "test"}]}).encode())
    class Provider:
        def propose(self, request, evidence):
            return ProposalResult("mock", "test", "UNAVAILABLE", "provider_unavailable", None, None, None)
    monkeypatch.setattr(script.urllib.request, "build_opener", lambda *args: Opener())
    monkeypatch.setattr("app.services.workflow.build_provider", lambda settings: Provider())
    result = script.evaluate()
    rows = {case["id"]: case for case in result["cases"]}
    assert rows["supported"]["decision"] == "UNAVAILABLE"
    assert rows["supported"]["provider_calls"] == 1
    assert rows["unsupported"]["provider_calls"] == 0
    assert rows["unsupported"]["llm_http"] == 409
