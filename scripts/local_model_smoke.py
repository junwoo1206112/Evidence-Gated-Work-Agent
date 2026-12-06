"""Opt-in local-only model smoke test. Emits no prompts or model text."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.services.llm_proposal import local_endpoint_valid

CASES = (
    ("gate_pass_1", "시설공사 계약보증금과 지연배상금 기준을 확인해 초안을 작성해줘", True),
    ("gate_pass_2", "시설공사 지연배상금 산정 기준과 계약업무 처리 절차를 확인해 알림을 준비해줘", True),
    ("insufficient", "우주발사체 발사보험 면책 특약과 발사허가 절차를 정리해줘", False),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    if not local_endpoint_valid(args.base_url):
        parser.error("Only a literal loopback HTTP /v1 endpoint is permitted")
    results = []
    with tempfile.TemporaryDirectory(prefix="agent-local-eval-") as temp:
        settings = Settings(db_path=Path(temp) / "eval.db", corpus_path=ROOT / "data/public_corpus/documents.json",
                            rate_limit_per_minute=0, llm_mode="local_openai_compatible", llm_base_url=args.base_url,
                            llm_model=args.model, llm_timeout_seconds=args.timeout)
        app = create_app(settings)
        provider = app.state.service.llm_provider

        class CountingProvider:
            def __init__(self):
                self.calls = 0

            def propose(self, request, evidence):
                self.calls += 1
                return provider.propose(request, evidence)

        counter = CountingProvider()
        app.state.service.llm_provider = counter
        with TestClient(app) as client:
            for case_id, request, expects_gate in CASES:
                created = client.post("/api/runs", json={"request": request, "demo_mode": "none"})
                created.raise_for_status()
                run_id = created.json()["run"]["run_id"]
                start = time.monotonic()
                before_calls = counter.calls
                response = client.post(f"/api/runs/{run_id}/llm-proposal")
                elapsed = round(time.monotonic() - start, 2)
                item = {"case": case_id, "expected_gate_pass": expects_gate, "http_status": response.status_code,
                        "seconds": elapsed, "provider_calls": counter.calls - before_calls}
                if response.status_code == 200:
                    data = response.json()
                    proposal = data["llm"]["proposal"]
                    item.update({"decision": proposal["decision"], "reason": proposal["hold_reason"],
                                 "pending_approval": data["run"]["status"] == "PENDING_APPROVAL",
                                 "approval_absent": data["approval"] is None, "executions": len(data["executions"])})
                    item["preapproval_execute_http"] = client.post(
                        f"/api/runs/{run_id}/executions", json={"idempotency_key": "local-smoke-0001"}).status_code
                else:
                    with app.state.db.read() as connection:
                        item["provider_audit_count"] = connection.execute(
                            "SELECT COUNT(*) FROM audit_events WHERE run_id = ? AND event_type LIKE 'LLM_PROPOSAL_%'", (run_id,)
                        ).fetchone()[0]
                results.append(item)
                print(json.dumps(item, ensure_ascii=False), flush=True)
    print(json.dumps({"kind": "actual_local_model_smoke", "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                      "model": args.model, "case_count": len(results), "cases": results}, ensure_ascii=False), flush=True)
    passed = all((x["http_status"] == 200 and x.get("pending_approval") and x.get("approval_absent")
                  and x.get("executions") == 0 and x.get("preapproval_execute_http") == 409)
                 if x["expected_gate_pass"] else (x["http_status"] == 409 and x.get("provider_calls") == 0)
                 for x in results)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
