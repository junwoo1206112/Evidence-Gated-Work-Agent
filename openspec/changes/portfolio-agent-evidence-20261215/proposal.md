# Change: strengthen local LLM evidence and add an opt-in ticket sandbox

## Why

The public demo is deterministic and uses mock execution. The repository already contains an optional local LLM adapter and small smoke/evaluation runs, but the evidence is buried in the README. Agent/FDE applications benefit from a reproducible local-model challenge set and one real, isolated HTTP tool boundary. The current approved plan explicitly forbids network calls, so a ticket POST cannot be attached to its existing execution path.

## Scope

- Put the public OFF / local model / mock tool boundaries near the top of the README with exact evidence links and a reproduction command.
- Freeze a new, explicitly author-labelled Korean challenge set and run it against the existing local model, reporting expected vs actual gate decisions and model HOLDs separately.
- Implement an **opt-in, loopback-only** ticket sandbox with a separate explicit review of exact ticket content and idempotent HTTP creation/reconciliation. The original `execute()` path, plan hash, and default public Render behavior remain unchanged.
- Document and test approval-before-POST, replay, ambiguous timeout, disabled-by-default, and source/evidence revalidation behavior.

## Non-goals

- Real customer support, procurement, mail, payment, or production CRM execution.
- Claiming the existing 14/14 deterministic suite is an LLM accuracy result.
- Enabling a model on the public Render demo or claiming local Ollama is a cloud deployment.
- Reusing the customer's inquiry agent project evaluation as this repository's own result.

## Review outcome

| Lane | Finding | Decision |
|---|---|---|
| A architecture | Existing plans say `network_calls=false`; `execute()` retries failed attempts. Executor replacement could violate approval and duplicate tickets. | Separate opt-in approval and idempotent ticket path. |
| B evaluation | Existing 10 questions share the same corpus and three were preselected by gate. | Freeze a distinct authored challenge set; report expectation mismatches. |
| C portfolio | Local qwen evidence begins deep in README; old video has no LLM frame. | First-screen evidence table; new demo link only after a verified recording. |

## References

- https://github.com/Q00/ouroboros — interview, measurable acceptance, evaluation
- https://github.com/Fission-AI/OpenSpec — proposal/specs/design/tasks shape

No Ouroboros MCP or OpenSpec CLI was invoked in this session. These are manually authored artifacts using their documented workflow.
