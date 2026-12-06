"""Compare fixed baseline and a narrow stopword candidate without model calls."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
import app.services.retrieval as retrieval

FILES = (ROOT / "evals/local_model_new_queries.json", ROOT / "evals/retrieval_holdout_2026-12-06.json")
CANDIDATE = frozenset({"관한", "내용"})


def compare() -> dict:
    original = retrieval.STOPWORDS
    baseline_words = original - CANDIDATE
    result = {"case_files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in FILES},
              "candidate_stopwords": sorted(CANDIDATE), "scope": "같은 14문서; 수작업 질의; 외부 일반화 성능 아님", "runs": {}}
    try:
        for name, words in (("baseline", baseline_words), ("candidate", baseline_words | CANDIDATE)):
            retrieval.STOPWORDS = words
            with tempfile.TemporaryDirectory(prefix="retrieval-comparison-") as td:
                settings = Settings(db_path=Path(td) / "cases.db", corpus_path=ROOT / "data/public_corpus/documents.json", rate_limit_per_minute=0)
                with TestClient(create_app(settings)) as client:
                    data = []
                    for path in FILES:
                        for case in json.loads(path.read_text(encoding="utf-8"))["cases"]:
                            response = client.post("/api/runs", json={"request": case["request"], "demo_mode": "none"})
                            response.raise_for_status()
                            body = response.json()
                            status = body["run"]["status"]
                            expected = set(case.get("expected_sources", []))
                            selected = {e["document_id"] for e in body["evidence"] if e["citation_valid"]}
                            data.append({"set": path.name, "id": case["id"], "expected_gate": case["expected_gate"],
                                         "state": status, "passed_gate": status == "PENDING_APPROVAL",
                                         "expected_sources_valid": expected.issubset(selected) if expected else None,
                                         "valid_document_ids": sorted(selected)})
                    result["runs"][name] = data
    finally:
        retrieval.STOPWORDS = original
    return result


if __name__ == "__main__":
    result = compare()
    out = ROOT / "evals/retrieval_candidate_comparison_2026-12-06.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for before, after in zip(result["runs"]["baseline"], result["runs"]["candidate"]):
        if before["state"] != after["state"] or before["valid_document_ids"] != after["valid_document_ids"]:
            print(before["set"], before["id"], before["state"], "->", after["state"],
                  "valid", before["valid_document_ids"], "->", after["valid_document_ids"])
    print("Saved", out)
