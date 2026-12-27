import io
import json
from types import SimpleNamespace

import pytest

from scripts import evaluate_klue_mrc_quote as script


def test_mock_fixture_is_not_reported_as_accuracy(monkeypatch):
    rows = [{"row_idx": n, "row": {"guid": str(n), "context": "가상 문서", "question": "질문",
             "answers": {"text": ["답"]}, "is_impossible": False}} for n in range(3)]
    class Opener:
        def open(self, url, timeout):
            data = {"rows": rows} if url == script.DATASET_URL else {"models": [{"name": "qwen2.5:3b", "digest": "mock"}]}
            return io.BytesIO(json.dumps(data).encode())
    class Provider:
        def propose(self, request, evidence):
            return SimpleNamespace(decision="HOLD", hold_reason="fixture", proposal=None)
    monkeypatch.setattr(script.urllib.request, "build_opener", lambda *args: Opener())
    monkeypatch.setattr(script, "build_provider", lambda settings: Provider())
    result = script.evaluate()
    assert len(result["cases"]) == 3
    assert all(case["decision"] == "HOLD" for case in result["cases"])
    assert "not independent model performance or MRC accuracy" in result["scope"]


def test_can_select_unused_validation_rows_without_claiming_accuracy(monkeypatch):
    rows = [{"row_idx": n, "row": {"guid": str(n), "context": "가상 문서", "question": "질문",
             "answers": {"text": ["답"]}, "is_impossible": False}} for n in range(30, 32)]
    class Opener:
        def open(self, url, timeout):
            data = {"rows": rows} if "offset=30&length=2" in url else {"models": [{"name": "qwen2.5:3b", "digest": "mock"}]}
            return io.BytesIO(json.dumps(data).encode())
    class Provider:
        def propose(self, request, evidence):
            return SimpleNamespace(decision="HOLD", hold_reason="fixture", proposal=None)
    monkeypatch.setattr(script.urllib.request, "build_opener", lambda *args: Opener())
    monkeypatch.setattr(script, "build_provider", lambda settings: Provider())
    result = script.evaluate(offset=30, length=2)
    assert result["dataset"].endswith("rows 30-31")
    assert len(result["cases"]) == 2
    assert "not independent model performance" in result["scope"]
    with pytest.raises(ValueError):
        script.evaluate(offset=-1)
