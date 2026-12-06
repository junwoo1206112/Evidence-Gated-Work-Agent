"""Offline-relative sentence selection plus opt-in local model on KLUE rows 0-2."""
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
from app.services.sentence_candidate_shadow import select, VERSION
from scripts.evaluate_klue_mrc_quote import DATASET_URL


def evaluate():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())
    with opener.open(DATASET_URL, timeout=20) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("dataset response too large")
    rows = json.loads(raw)["rows"]
    if [r["row_idx"] for r in rows] != [0, 1, 2]:
        raise ValueError("unexpected rows")
    with opener.open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        model = next((x for x in json.load(response).get("models", []) if x.get("name") == "qwen2.5:3b"), None)
    if not model:
        raise ValueError("model unavailable")
    provider = build_provider(Settings(db_path=Path(":memory:"), corpus_path=Path("unused"),
        llm_mode="local_openai_compatible", llm_base_url="http://127.0.0.1:11434/v1",
        llm_model="qwen2.5:3b", llm_timeout_seconds=30))
    results = []
    for item in rows:
        row = item["row"]
        spans = select(row["question"], row["context"], limit=3)
        answers = row["answers"]["text"] if not row["is_impossible"] else []
        # Labels are inspected after candidate selection only.
        contained = any(a and a in row["context"][s["start"]:s["end"]] for a in answers for s in spans)
        result = {"row_idx": item["row_idx"], "guid": row["guid"], "impossible": row["is_impossible"],
                  "candidate_count": len(spans), "answer_in_any_candidate": contained if answers else None,
                  "decision": "NOT_CALLED", "reason": "no_candidate", "seconds": 0}
        if spans:
            first = spans[0]
            excerpt = row["context"][first["start"]:first["end"]]
            evidence = [SimpleNamespace(document_id="sentence", title="KLUE-MRC", excerpt=excerpt)]
            start = time.monotonic()
            proposal = provider.propose(row["question"], evidence)
            result.update(decision=proposal.decision, reason=proposal.hold_reason,
                          seconds=round(time.monotonic() - start, 2))
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    return {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "model": "qwen2.5:3b",
            "model_digest": model.get("digest"), "dataset_sha256": hashlib.sha256(raw).hexdigest(),
            "dataset": "KLUE-MRC validation rows 0-2, CC BY-SA 4.0", "candidate_version": VERSION,
            "scope": "exploratory same 3 previously used rows; direct adapter; no gate, approval or execution",
            "cases": results}


if __name__ == "__main__":
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        raise SystemExit("Provide one new output path")
    data = evaluate()
    with open(sys.argv[1], "x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write("\n")
