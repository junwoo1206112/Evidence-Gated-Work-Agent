"""Exploratory external-dataset/local-model quote check, not MRC accuracy."""
from __future__ import annotations
import hashlib
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import Settings
from app.services.llm_proposal import _DenyRedirect, build_provider

DATASET_URL = "https://datasets-server.huggingface.co/rows?dataset=klue%2Fklue&config=mrc&split=validation&offset=0&length=3"


def evaluate() -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())
    with opener.open(DATASET_URL, timeout=20) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("dataset response too large")
    rows = json.loads(raw)["rows"]
    if [r["row_idx"] for r in rows] != [0, 1, 2]:
        raise ValueError("unexpected rows")
    with opener.open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        info = next((m for m in json.load(response).get("models", []) if m.get("name") == "qwen2.5:3b"), None)
    if not info:
        raise RuntimeError("local model unavailable; no download")
    provider = build_provider(Settings(db_path=Path(":memory:"), corpus_path=Path("unused"),
        llm_mode="local_openai_compatible", llm_base_url="http://127.0.0.1:11434/v1",
        llm_model="qwen2.5:3b", llm_timeout_seconds=30))
    results = []
    for item in rows:
        row = item["row"]
        answers = row["answers"]["text"]
        evidence = [SimpleNamespace(document_id="context", title="KLUE-MRC validation", excerpt=row["context"])]
        start = time.monotonic()
        result = provider.propose(row["question"], evidence)
        # The adapter requires copying the whole passage, so finding gold text
        # in a returned quote is NOT an answer or model reasoning metric.
        claims = (result.proposal or {}).get("claims", [])
        copied_gold = bool(answers and any(answer and answer in claim["text"] for answer in answers for claim in claims))
        result_row = {"row_idx": item["row_idx"], "guid": row["guid"], "impossible": row["is_impossible"],
                      "context_chars": len(row["context"]), "decision": result.decision,
                      "reason": result.hold_reason, "seconds": round(time.monotonic() - start, 2),
                      "gold_in_returned_quote": copied_gold if answers else None}
        results.append(result_row)
        print(json.dumps(result_row, ensure_ascii=False), flush=True)
    return {"date_utc": datetime.now(timezone.utc).isoformat(), "dataset": "klue/klue:mrc:validation rows 0-2",
            "source": "https://huggingface.co/datasets/klue/klue", "license": "CC-BY-SA-4.0",
            "dataset_response_sha256": hashlib.sha256(raw).hexdigest(), "model": "qwen2.5:3b",
            "model_digest": info.get("digest"), "cases": results,
            "scope": "3 fixed rows; direct provider; whole-passage quoting; not independent model performance or MRC accuracy"}


if __name__ == "__main__":
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        raise SystemExit("Provide one new output path")
    report = evaluate()
    with open(sys.argv[1], "x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
