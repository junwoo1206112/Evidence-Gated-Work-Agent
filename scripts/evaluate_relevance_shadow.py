"""Run a non-authoritative diagnostic on fixed cases; never call a model."""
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
from app.services.relevance_shadow import diagnose

cases_path = ROOT / "evals/relevance_shadow_cases_2026-12-06.json"
output_path = ROOT / "evals/relevance_shadow_results_2026-12-06.json"


def main() -> int:
    raw = cases_path.read_bytes()
    cases = json.loads(raw)
    results = []
    with tempfile.TemporaryDirectory(prefix="relevance-shadow-") as td:
        settings = Settings(db_path=Path(td) / "test.db", corpus_path=ROOT / "data/public_corpus/documents.json", rate_limit_per_minute=0)
        app = create_app(settings)
        by_id = {doc.document_id: doc for doc in app.state.corpus.documents}
        with TestClient(app) as client:
            for case in cases["cases"]:
                response = client.post("/api/runs", json={"request": case["request"], "demo_mode": "none"})
                response.raise_for_status()
                data = response.json()
                valid_ids = [record["document_id"] for record in data["evidence"] if record["citation_valid"]]
                diagnostic = diagnose(case["request"], [by_id[key] for key in valid_ids])
                actual = "pass" if data["run"]["status"] == "PENDING_APPROVAL" else "block"
                item = {"id": case["id"], "expected_gate": case["expected_gate"], "actual_gate": actual,
                        "status": data["run"]["status"], "gate_category": data["run"]["gate_category"],
                        "valid_document_ids": valid_ids, "expected_sources_valid": set(case.get("expected_sources", [])).issubset(valid_ids) if case.get("expected_sources") else None,
                        "shadow": diagnostic}
                results.append(item)
                print(case["id"], "expected", case["expected_gate"], "actual", actual,
                      "shadow_unrecognized", diagnostic["unrecognized_query_terms"], flush=True)
    report = {"case_sha256": hashlib.sha256(raw).hexdigest(), "scope": cases["scope"], "model_calls": 0,
              "authority": "diagnostic only; not integrated into gate", "cases": results}
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
