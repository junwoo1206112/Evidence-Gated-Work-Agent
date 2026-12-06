"""Isolated end-to-end local model exercise with COUNTERFACTUAL public-tier fixtures."""
from __future__ import annotations
import json
import hashlib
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
from app.services.llm_proposal import _DenyRedirect
import urllib.request

FIXTURE = ROOT / "evals/phase4_new_synthetic_v1.json"


def evaluate() -> dict:
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())
    with opener.open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        info = next((x for x in json.load(response).get("models", []) if x.get("name") == "qwen2.5:3b"), None)
    if not info:
        raise RuntimeError("Local model is not installed; no download performed")
    docs = []
    for item in fixture["documents"]:
        if not item["url"].startswith("https://"):
            continue
        docs.append({"document_id": item["id"], "title": "가상 도서관 규정", "section": item["section"],
                     "source_url": item["url"], "source_tier": "public_summary", "excerpt_type": "summary",
                     "usage_basis": "synthetic test only; not public", "excerpt": item["sentence"],
                     "content": item["sentence"], "policy_key": item.get("policy_key"),
                     "policy_scope": item.get("policy_scope"), "policy_value": item.get("policy_value"),
                     "effective_from": None, "effective_to": item.get("effective_to")})
    cases = [("supported", "도서 대출 기한과 도서 대출 연장 확인해줘"),
             ("unsupported", "달 기지 외계인 우주 보험 절차를 확인해줘")]
    results = []
    with tempfile.TemporaryDirectory(prefix="agent-synthetic-flow-") as tmp:
        corpus_path = Path(tmp) / "corpus.json"
        corpus_path.write_text(json.dumps({"corpus_version": "test-only-v1", "documents": docs}, ensure_ascii=False), encoding="utf-8")
        settings = Settings(db_path=Path(tmp) / "test.db", corpus_path=corpus_path, allowed_hosts=("test.invalid",),
                            min_excerpt_chars=10, rate_limit_per_minute=0, llm_mode="local_openai_compatible",
                            llm_base_url="http://127.0.0.1:11434/v1", llm_model="qwen2.5:3b", llm_timeout_seconds=30)
        app = create_app(settings)
        provider = app.state.service.llm_provider
        class CountingProvider:
            calls = 0
            def propose(self, request, evidence):
                self.calls += 1
                return provider.propose(request, evidence)
        app.state.service.llm_provider = counter = CountingProvider()
        with TestClient(app) as client:
            for ident, request in cases:
                response = client.post("/api/runs", json={"request": request, "demo_mode": "none"})
                response.raise_for_status()
                body = response.json()
                before = counter.calls
                start = time.monotonic()
                llm = client.post(f"/api/runs/{body['run']['run_id']}/llm-proposal")
                item = {"id": ident, "gate_status": body["run"]["status"], "gate_category": body["gate"]["category"],
                        "llm_http": llm.status_code, "provider_calls": counter.calls - before,
                        "seconds": round(time.monotonic() - start, 2)}
                if llm.status_code == 200:
                    result = llm.json()
                    item.update({"decision": result["llm"]["proposal"]["decision"],
                                 "reason": result["llm"]["proposal"]["hold_reason"],
                                 "approval_absent": result["approval"] is None,
                                 "execution_count": len(result["executions"])})
                results.append(item)
                print(json.dumps(item, ensure_ascii=False), flush=True)
    return {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "model": "qwen2.5:3b",
            "model_digest": info.get("digest"), "fixture_sha256": hashlib.sha256(raw).hexdigest(),
            "scope": "isolated synthetic public-tier fixture, not actual public sources; no approval or execution",
            "cases": results}


if __name__ == "__main__":
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        raise SystemExit("Provide a new output path; existing files are not overwritten")
    result = evaluate()
    with open(sys.argv[1], "x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
