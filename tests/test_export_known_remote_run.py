import io
import json

import pytest

from scripts import export_known_remote_run as exporter


def test_export_known_run_writes_private_snapshot_once(tmp_path, monkeypatch):
    run_id = "run_" + "a" * 32
    payload = {"run": {"run_id": run_id}, "audit": [{"seq": 1}],
               "evidence": [], "audit_chain": {"valid": True}}
    monkeypatch.setattr(exporter, "urlopen", lambda *_args, **_kwargs:
                        io.BytesIO(json.dumps(payload).encode("utf-8")))
    path = tmp_path / "private" / "run.json"
    result = exporter.export_run("https://example.onrender.com", run_id, path)
    assert result["audit_events"] == 1
    assert json.loads(path.read_text(encoding="utf-8")) == payload
    with pytest.raises(ValueError, match="exists"):
        exporter.export_run("https://example.onrender.com", run_id, path)


def test_export_rejects_mismatched_remote_run(tmp_path, monkeypatch):
    run_id = "run_" + "a" * 32
    monkeypatch.setattr(exporter, "urlopen", lambda *_args, **_kwargs:
                        io.BytesIO(json.dumps({"run": {"run_id": "other"}, "audit": [],
                                               "evidence": []}).encode("utf-8")))
    path = tmp_path / "run.json"
    with pytest.raises(ValueError, match="different run ID"):
        exporter.export_run("https://example.onrender.com", run_id, path)
    assert not path.exists()
