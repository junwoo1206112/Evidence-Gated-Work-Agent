import hashlib
import json

import pytest

from scripts import evaluate_financebench_original_pdf as benchmark


def test_offline_original_pdf_must_be_present_and_match_hash(tmp_path):
    expected = hashlib.sha256(b"original pdf").hexdigest()
    path = tmp_path / "source.pdf"
    with pytest.raises(FileNotFoundError, match="offline source missing"):
        benchmark.fetch_verified("https://example.org/file.pdf", expected, path, offline=True)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        benchmark.fetch_verified("https://example.org/file.pdf", expected, path, offline=True)


def test_changed_benchmark_question_stops_before_pdf_scoring(tmp_path, monkeypatch):
    row = {"financebench_id": "id1", "doc_name": "FILE_2022_10K",
           "question": "changed", "evidence": [{"evidence_page_num": 2,
                                            "evidence_text": "reference"}]}
    raw = (json.dumps(row) + "\n").encode()
    manifest = {"source_commit": "a" * 40,
                "dataset_jsonl_sha256": hashlib.sha256(raw).hexdigest(),
                "documents": [{"doc_name": "FILE_2022_10K", "pdf_sha256": "unused"}],
                "cases": [{"financebench_id": "id1", "doc_name": "FILE_2022_10K",
                           "question_sha256": hashlib.sha256(b"original").hexdigest(),
                           "evidence_pages": [2],
                           "evidence_text_sha256": [hashlib.sha256(b"reference").hexdigest()]}]}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(benchmark, "fetch_verified", lambda *_args: raw)
    with pytest.raises(ValueError, match="question text changed"):
        benchmark.evaluate(path, tmp_path, offline=True)
