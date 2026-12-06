"""Opt-in local-only adapter experiment with synthetic evidence; no gate."""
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

FIXTURE = ROOT / "evals/phase5_synthetic_local_v1.json"


def evaluate(fixture_path: Path = FIXTURE) -> dict:
    raw = fixture_path.read_bytes()
    spec = json.loads(raw)
    # Fixed literal loopback; proxy and redirects disabled for discovery too.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())
    with opener.open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        tags = json.load(response)
    model = "qwen2.5:3b"
    info = next((m for m in tags.get("models", []) if m.get("name") == model), None)
    if not info:
        raise RuntimeError("Local model unavailable; no download performed")
    settings = Settings(db_path=Path(":memory:"), corpus_path=Path("unused"),
                        llm_mode="local_openai_compatible", llm_base_url="http://127.0.0.1:11434/v1",
                        llm_model=model, llm_timeout_seconds=30)
    provider = build_provider(settings)
    rows = []
    for case in spec["cases"]:
        evidence = [SimpleNamespace(**item) for item in case["evidence"]]
        start = time.monotonic()
        result = provider.propose(case["request"], evidence)
        rows.append({"id": case["id"], "seconds": round(time.monotonic() - start, 2),
                     "decision": result.decision, "reason": result.hold_reason,
                     "provider": result.provider, "input_sha256": result.input_sha256,
                     "output_sha256": result.output_sha256})
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    return {"date_utc": datetime.now(timezone.utc).isoformat(), "model": model,
            "model_digest": info.get("digest"), "fixture_sha256": hashlib.sha256(raw).hexdigest(),
            "case_count": len(rows), "timeout_seconds": 30, "cases": rows,
            "scope": "actual local adapter only; synthetic evidence; no gate, approval, execution, or external API"}


if __name__ == "__main__":
    # Caller chooses an output path; exclusive creation protects prior results.
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python scripts/evaluate_phase5_local.py NEW_OUTPUT_FILE [CASE_FILE]")
    if Path(sys.argv[1]).exists():
        raise SystemExit("Output already exists; no model calls performed")
    result = evaluate(Path(sys.argv[2]) if len(sys.argv) == 3 else FIXTURE)
    with open(sys.argv[1], "x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
