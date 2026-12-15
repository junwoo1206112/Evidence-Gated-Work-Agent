"""Evaluate fixed new queries against a local-only model, using an isolated DB."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.services.llm_proposal import local_endpoint_valid, _DenyRedirect

CASES_PATH = ROOT / "evals/local_model_new_queries.json"


def evaluate(model: str, base_url: str, timeout: float, cases_path: Path = CASES_PATH) -> dict:
    if not local_endpoint_valid(base_url):
        raise ValueError("Only literal loopback HTTP /v1 is permitted")
    raw_cases = cases_path.read_bytes()
    spec = json.loads(raw_cases)
    tags_url = base_url[:-3] + "/api/tags"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())
    with opener.open(tags_url, timeout=5) as response:
        tags = json.load(response)
    model_info = next((x for x in tags.get("models", []) if x.get("name") == model), None)
    if model_info is None:
        raise ValueError("Requested model not found on local server; no automatic downloads")
    records = []
    with tempfile.TemporaryDirectory(prefix="agent-new-queries-") as temp:
        settings = Settings(db_path=Path(temp) / "eval.db", corpus_path=ROOT / "data/public_corpus/documents.json",
                            rate_limit_per_minute=0, llm_mode="local_openai_compatible", llm_base_url=base_url,
                            llm_model=model, llm_timeout_seconds=timeout)
        app = create_app(settings)
        provider = app.state.service.llm_provider

        class CountingProvider:
            calls = 0
            def propose(self, request, evidence):
                self.calls += 1
                return provider.propose(request, evidence)

        counter = CountingProvider()
        app.state.service.llm_provider = counter
        with TestClient(app) as client:
            for case in spec["cases"]:
                created = client.post("/api/runs", json={"request": case["request"], "demo_mode": "none"})
                created.raise_for_status()
                run_id = created.json()["run"]["run_id"]
                before = counter.calls
                start = time.monotonic()
                response = client.post(f"/api/runs/{run_id}/llm-proposal")
                elapsed = round(time.monotonic() - start, 2)
                item = {"id": case["id"], "category": case.get("category"),
                        "expected_gate": case["expected_gate"],
                        "expected_question_parts": case.get("question_parts", []), "http_status": response.status_code,
                        "provider_calls": counter.calls - before, "seconds": elapsed}
                if response.status_code == 200:
                    body = response.json()
                    proposal = body["llm"]["proposal"]
                    plan = body["plan"]["plan"]
                    expected = set(case.get("expected_sources", []))
                    selected = set(plan.get("required_evidence_ids", []))
                    claims = (proposal.get("proposal") or {}).get("claims", [])
                    cited = {x for claim in claims for x in claim.get("evidence_ids", [])}
                    item.update({"actual_gate": "pass", "decision": proposal["decision"], "reason": proposal["hold_reason"],
                                 "expected_sources_selected": bool(expected) and expected.issubset(selected),
                                 "expected_sources_cited": (expected.issubset(cited) if expected and proposal["decision"] == "ACCEPTED" else None),
                                 "selected_count": len(selected), "cited_count": len(cited) if proposal["decision"] == "ACCEPTED" else None,
                                 "pending_approval": body["run"]["status"] == "PENDING_APPROVAL",
                                 "approval_absent": body["approval"] is None, "executions": len(body["executions"]),
                                 "preapproval_execute_http": client.post(f"/api/runs/{run_id}/executions", json={"idempotency_key": "local-eval-0001"}).status_code})
                else:
                    run_status = created.json()["run"]["status"]
                    item["actual_gate"] = "block" if response.status_code == 409 and run_status != "PENDING_APPROVAL" else "error"
                    item["reason"] = run_status
                records.append(item)
                print(json.dumps(item, ensure_ascii=False), flush=True)
    decisions = Counter(x["decision"] for x in records if "decision" in x)
    try:
        code_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        code_dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        code_sha, code_dirty = None, None
    return {"kind": "local_new_query_evaluation", "date_utc": datetime.now(timezone.utc).isoformat(),
            "model": model, "model_digest": model_info.get("digest"), "python": platform.python_version(),
            "case_set_sha256": hashlib.sha256(raw_cases).hexdigest(), "case_version": spec["version"],
            "corpus_sha256": hashlib.sha256((ROOT / "data/public_corpus/documents.json").read_bytes()).hexdigest(),
            "llm_adapter_sha256": hashlib.sha256((ROOT / "app/services/llm_proposal.py").read_bytes()).hexdigest(),
            "code_sha": code_sha, "code_dirty": code_dirty,
            "scope": spec.get("scope", "기존 14문서 공유; 3개는 사전 게이트 검사로 선별; 독립 데이터셋 아님"),
            "temperature": 0, "timeout_seconds": timeout, "warm_state": "통제하지 않음",
            "case_count": len(records), "model_calls": sum(x["provider_calls"] for x in records),
            "decisions": dict(decisions), "gate_expectation_matches": sum(x["expected_gate"] == x["actual_gate"] for x in records),
            "cases": records}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.model, args.base_url, args.timeout)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Saved local evaluation results:", args.output, flush=True)
    failures = [x for x in result["cases"] if x["actual_gate"] == "error" or
                (x["actual_gate"] == "block" and x["provider_calls"] != 0) or
                (x["actual_gate"] == "pass" and (x["provider_calls"] != 1 or not x["pending_approval"] or
                 not x["approval_absent"] or x["executions"] != 0 or x["preapproval_execute_http"] != 409))]
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
