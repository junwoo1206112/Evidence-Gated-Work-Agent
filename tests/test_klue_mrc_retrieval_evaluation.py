import json

import pytest

from scripts import evaluate_klue_mrc_retrieval as benchmark


def test_manifest_rejects_changed_human_label(tmp_path, monkeypatch):
    row = {"guid": "g1", "context": "원문", "question": "질문", "is_impossible": False,
           "answers": {"text": ["원문"], "answer_start": [0]}}
    manifest = {"dataset_url": "https://example.org", "dataset_revision": "r1",
                "rows": [{"offset": 100, "guid": "g1", "sha256": benchmark.fingerprint(row)}]}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(benchmark, "fetch_row", lambda _: {**row, "answers": {"text": ["다름"], "answer_start": [0]}})
    with pytest.raises(ValueError, match="row changed"):
        benchmark.evaluate(path)
