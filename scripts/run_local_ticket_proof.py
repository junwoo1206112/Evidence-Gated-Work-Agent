"""Run actual local-model -> explicit demo review -> loopback HTTP ticket proof.

This script is an opt-in synthetic integration experiment. It performs a demo
review automatically only when the operator passes --acknowledge-demo-review.
It is not real reviewer authentication or a production workflow.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import secrets
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.local_sandbox_demo import create_app as create_demo_app
from app.sandbox_ticket_service import create_app as create_sink_app
from app.services.llm_proposal import _DenyRedirect, local_endpoint_valid

CASE_FILE = ROOT / "evals/local_model_challenge_20261215.json"
CASE_ID = "challenge_supported_04"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--acknowledge-demo-review", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "evals/local_ticket_proof_20261215.json")
    args = parser.parse_args()
    if not args.acknowledge_demo_review:
        parser.error("This performs a synthetic demo review. Pass --acknowledge-demo-review to run.")
    if not local_endpoint_valid(args.base_url):
        parser.error("Only a literal loopback HTTP /v1 model endpoint is permitted")

    cases = json.loads(CASE_FILE.read_text(encoding="utf-8"))["cases"]
    case = next(item for item in cases if item["id"] == CASE_ID)
    tags_url = args.base_url[:-3] + "/api/tags"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())
    with opener.open(tags_url, timeout=5) as response:
        model_info = next((x for x in json.load(response).get("models", []) if x.get("name") == args.model), None)
    if model_info is None:
        parser.error("Model not installed locally; this script never downloads models")

    port = free_port()
    server = uvicorn.Server(uvicorn.Config(create_sink_app(), host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    old_origin = os.environ.get("EGWA_LOCAL_TICKET_ORIGIN")
    os.environ["EGWA_LOCAL_TICKET_ORIGIN"] = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.02)
        if not server.started:
            raise RuntimeError("Local ticket sink did not start")
        with tempfile.TemporaryDirectory(prefix="egwa-local-ticket-") as temp:
            settings = Settings(
                db_path=Path(temp) / "agent.db", corpus_path=ROOT / "data/public_corpus/documents.json",
                conflict_anchor_key=secrets.token_hex(32), rate_limit_per_minute=0,
                llm_mode="local_openai_compatible", llm_base_url=args.base_url,
                llm_model=args.model, llm_timeout_seconds=args.timeout,
            )
            app = create_demo_app(settings)
            with TestClient(app) as client:
                created = client.post("/api/runs", json={"request": case["request"]})
                created.raise_for_status()
                run_id = created.json()["run"]["run_id"]
                preapproval_ticket = client.post(f"/local-sandbox/{run_id}/execute", json={"idempotency_key": "ticket-proof-0001"})
                started = time.monotonic()
                proposed = client.post(f"/api/runs/{run_id}/llm-proposal")
                model_seconds = round(time.monotonic() - started, 2)
                result = {
                    "kind": "actual_local_model_local_http_ticket_proof",
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(), "case_id": CASE_ID,
                    "model": args.model, "model_digest": model_info.get("digest"),
                    "case_sha256": hashlib.sha256(CASE_FILE.read_bytes()).hexdigest(),
                    "corpus_sha256": hashlib.sha256(settings.corpus_path.read_bytes()).hexdigest(),
                    "python": platform.python_version(), "model_seconds": model_seconds,
                    "preapproval_ticket_http": preapproval_ticket.status_code,
                    "proposal_http": proposed.status_code,
                    "demo_review_not_real_authentication": True,
                    "local_sandbox_only": True,
                }
                if proposed.status_code != 200:
                    result["stop_reason"] = "gate_block_or_model_error"
                else:
                    detail = proposed.json()
                    proposal = detail["llm"]["proposal"]
                    result["proposal_decision"] = proposal["decision"]
                    result["proposal_reason"] = proposal["hold_reason"]
                    if proposal["decision"] != "ACCEPTED":
                        result["stop_reason"] = "proposal_not_accepted"
                    else:
                        docs = detail["conflict_scope"]["required_document_ids"]
                        items = [{"document_id": doc_id, "status": "clear", "reason": "합성 데모 검토"} for doc_id in docs]
                        review = client.post(f"/api/runs/{run_id}/conflict-review", json={"items": items})
                        review.raise_for_status()
                        approval = client.post(f"/api/runs/{run_id}/approval", json={"decision": "approve", "reason": "합성 데모 승인"})
                        approval.raise_for_status()
                        preview = client.post(f"/local-sandbox/{run_id}/prepare")
                        preview.raise_for_status()
                        result["ticket_preview_hash"] = preview.json()["bound_hash"]
                        blocked = client.post(f"/local-sandbox/{run_id}/execute", json={"idempotency_key": "ticket-proof-0001"})
                        result["separate_review_block_http"] = blocked.status_code
                        approved = client.post(f"/local-sandbox/{run_id}/approve", json={"bound_hash": preview.json()["bound_hash"]})
                        approved.raise_for_status()
                        first = client.post(f"/local-sandbox/{run_id}/execute", json={"idempotency_key": "ticket-proof-0001"})
                        first.raise_for_status()
                        replay = client.post(f"/local-sandbox/{run_id}/execute", json={"idempotency_key": "ticket-proof-0001"})
                        replay.raise_for_status()
                        ticket_id = first.json()["ticket_id"]
                        with opener.open(f"http://127.0.0.1:{port}/tickets/{ticket_id}", timeout=5) as response:
                            fetched = json.load(response)
                        result.update({"ticket_created": fetched["source_run_id"] == run_id,
                                       "ticket_retrieved": fetched["ticket_id"] == ticket_id,
                                       "replay_same_ticket": replay.json()["ticket_id"] == ticket_id,
                                       "default_mock_executions": len(client.get(f"/api/runs/{run_id}").json()["executions"]),
                                       "ticket_id": ticket_id})
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ticket_created") and result.get("ticket_retrieved") and result.get("replay_same_ticket") and result.get("separate_review_block_http") == 409 and result["preapproval_ticket_http"] == 409 else 1
    finally:
        if old_origin is None:
            os.environ.pop("EGWA_LOCAL_TICKET_ORIGIN", None)
        else:
            os.environ["EGWA_LOCAL_TICKET_ORIGIN"] = old_origin
        server.should_exit = True
        thread.join(timeout=3)


if __name__ == "__main__":
    raise SystemExit(main())
