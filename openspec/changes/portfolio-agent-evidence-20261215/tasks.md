# Tasks

- [x] P0: Inspect current local LLM adapter, approval/execution contract, and prior evaluation; document A/B/C findings.
- [x] P1: Add top-of-README mode/evidence table and reproducible local command, preserving OFF/mock disclosures.
- [x] P2: Freeze 12+ authored challenge cases, then run and save the actual local model results with mismatches and failure reasons. See `evals/local_model_challenge_20261215_results.json`.
- [x] P3: Add separate disabled-by-default local ticket review/execute contract and sandbox service. Do not change existing mock `execute()`.
- [x] P4: Test denial, exact-hash binding, POST+GET, idempotency, uncertain timeout, and endpoint restriction. See `tests/test_sandbox_ticket_bridge.py` and `evals/local_ticket_proof_20261215.json`.
- [x] P5: Record and inspect a 35-second silent captioned walkthrough generated from actual local-model and ticket result JSON. It shows success, HOLD, blocked cases, and limits; it is explicitly not live inference footage.
- [x] P6: Run full regression (286 passed, one upstream deprecation warning), update README with only observed results, and record remaining limits.

All listed tasks are complete within this local evidence scope. A live inference screen recording is a separate optional follow-up; the prior release video demonstrates deterministic gate/approval/audit, not local LLM.
