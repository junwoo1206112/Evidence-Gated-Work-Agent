# Design

## Boundaries

1. The existing deterministic EvidenceGate, plan, approval, mock execution, and 14/14 suite retain their semantics.
2. The optional LLM remains non-authoritative. A successful quote check proves only excerpt equality.
3. The new ticket path is local-only, disabled by default, and has its **own review of the exact ticket payload**. Existing plan approval alone cannot authorize a network call.
4. Ticket transport is a separate HTTP service on a literal loopback address. The model cannot choose its URL, method, or arguments.
5. Idempotency is enforced at both the Agent and the sandbox. On uncertain POST outcome, look up the key before a retry; if still uncertain, hold for manual reconciliation.

## Evaluation

`evals/local_model_challenge_20261215.json` is written before execution and tagged as author-created, same 14-document corpus, not an independent blinded dataset. `scripts/evaluate_local_challenge.py` uses a temporary DB and literal loopback Ollama, captures model digest, case/corpus/prompt hashes, code revision plus dirty flag, provider call count, gate result, proposal decision, latency and approval/execution invariants. The output is a local-model experiment, never a customer-task accuracy claim. No scores are published until the script runs.

## Ticket protocol

The ticket preview contains a fixed synthetic title, source `run_id`, approved `plan_hash`, model name, and the accepted citation claims. The review endpoint binds a canonical SHA-256 hash of that exact payload. The execute endpoint rechecks run status, plan, approval, evidence, conflict review, integrity, and payload hash before POST. The sandbox stores idempotency keys in process memory and supports GET by key for reconciliation. Network configuration permits only literal loopback with an explicit port; proxies and redirects are denied.

The endpoint and documentation state that the ticket is synthetic and local. The demo script acknowledges a synthetic review; there is no reviewer authentication. Intent approvals and sink tickets disappear on process restart. The application cannot be deployed in this mode without independent authentication and durable storage work.
