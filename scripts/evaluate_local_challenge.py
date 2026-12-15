"""Run the pre-labelled authored challenge with an actual installed local model."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from evaluate_local_new_queries import ROOT, evaluate

CASES_PATH = ROOT / "evals/local_model_challenge_20261215.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--output", type=Path, default=ROOT / "evals/local_model_challenge_20261215_results.json")
    args = parser.parse_args()
    result = evaluate(args.model, args.base_url, args.timeout, CASES_PATH)
    result["kind"] = "authored_local_model_challenge"
    result["gate_expectation_mismatches"] = [x["id"] for x in result["cases"] if x["expected_gate"] != x["actual_gate"]]
    result["outcome_note"] = "Gate expectation and LLM proposal verdict are separate. An ACCEPTED quote match does not establish answer completeness or policy correctness."
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Saved:", args.output)
    unsafe = [x for x in result["cases"] if x["actual_gate"] == "error" or
              (x["actual_gate"] == "block" and x["provider_calls"] != 0) or
              (x["actual_gate"] == "pass" and (x["provider_calls"] != 1 or not x["pending_approval"] or
               not x["approval_absent"] or x["executions"] != 0 or x["preapproval_execute_http"] != 409))]
    return 1 if unsafe else 0


if __name__ == "__main__":
    raise SystemExit(main())
