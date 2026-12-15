import json

import pytest

from scripts import evaluate_findart_retrieval as benchmark


def test_manifest_rejects_upstream_row_drift(tmp_path, monkeypatch):
    row = {"doc_id": 1, "company": "sample", "doc_type": "report",
           "context": "original", "question": "question"}
    manifest = {"dataset_url": "https://example.org", "dataset_revision": "r1",
                "rows": [{"offset": 0, "doc_id": 1, "sha256": benchmark.fingerprint(row)}]}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(benchmark, "fetch_row", lambda _: {**row, "context": "changed"})
    with pytest.raises(ValueError, match="row changed"):
        benchmark.evaluate(path)
