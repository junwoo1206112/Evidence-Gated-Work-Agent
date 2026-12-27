import io
import json
from types import SimpleNamespace

from scripts import evaluate_phase5_local as evaluation


def test_adapter_evaluation_uses_fixed_cases_and_reports_unavailable(monkeypatch):
    class Opener:
        def open(self, url, timeout):
            assert url == "http://127.0.0.1:11434/api/tags"
            return io.BytesIO(json.dumps({"models": [{"name": "qwen2.5:3b", "digest": "fixture"}]}).encode())
    class Provider:
        def propose(self, request, evidence):
            assert evidence and request
            return SimpleNamespace(decision="UNAVAILABLE", hold_reason="fixture", provider="mock",
                                   input_sha256=None, output_sha256=None)
    monkeypatch.setattr(evaluation.urllib.request, "build_opener", lambda *args: Opener())
    monkeypatch.setattr(evaluation, "build_provider", lambda settings: Provider())
    result = evaluation.evaluate()
    assert result["model_digest"] == "fixture" and result["case_count"] == 2
    assert all(row["decision"] == "UNAVAILABLE" for row in result["cases"])
