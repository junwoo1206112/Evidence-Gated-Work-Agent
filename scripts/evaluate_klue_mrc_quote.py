"""Exploratory external-dataset/local-model quote check, not MRC accuracy."""
from __future__ import annotations
import argparse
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


def evaluate(offset: int = 0, length: int = 3) -> dict:
    if offset < 0 or not 1 <= length <= 10:
        raise ValueError("offset must be nonnegative and length must be 1..10")
    dataset_url = DATASET_URL if (offset, length) == (0, 3) else (
        f"https://datasets-server.huggingface.co/rows?dataset=klue%2Fklue&config=mrc&split=validation&offset={offset}&length={length}"
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())
    with opener.open(dataset_url, timeout=20) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("dataset response too large")
    rows = json.loads(raw)["rows"]
    if [r["row_idx"] for r in rows] != list(range(offset, offset + length)):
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
    return {"date_utc": datetime.now(timezone.utc).isoformat(), "dataset": f"klue/klue:mrc:validation rows {offset}-{offset + length - 1}",
            "source": "https://huggingface.co/datasets/klue/klue", "license": "CC-BY-SA-4.0",
            "dataset_response_sha256": hashlib.sha256(raw).hexdigest(), "model": "qwen2.5:3b",
            "model_digest": info.get("digest"), "cases": results,
            "scope": f"{length} fixed rows; direct provider; whole-passage quoting; not independent model performance or MRC accuracy"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exploratory KLUE-MRC quote check; not an accuracy benchmark")
    parser.add_argument("output", type=Path)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--length", type=int, default=3)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output path already exists")
    report = evaluate(offset=args.offset, length=args.length)
    with open(args.output, "x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
