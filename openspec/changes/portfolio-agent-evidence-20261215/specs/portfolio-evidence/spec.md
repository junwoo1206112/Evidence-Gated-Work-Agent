# Portfolio Agent Evidence

## ADDED Requirements

### Requirement: Distinguish public and local model modes
The README SHALL show public LLM OFF, actual local-model evidence, and mock external action status near the first screen with dated links and reproduction commands.

#### Scenario: Recruiter opens README
- **WHEN** the top section is read
- **THEN** the reader can tell which results used an actual model, which used fixed tests, and which execution was mocked.

### Requirement: Fixed authored local-model challenge
The repository SHALL include a versioned, author-labelled challenge set separate from the prior smoke and ten-query set, and SHALL record expected versus observed gate decisions without hiding unexpected passes or blocks.

#### Scenario: Run challenge with local model
- **WHEN** a selected installed model is called on the fixed cases
- **THEN** the result stores model/corpus/case/prompt/code version, per-case decision, reason, provider calls, latency, and preapproval execution status.

### Requirement: Separate opt-in sandbox ticket authority
The default workflow SHALL retain network-free mock semantics. A sandbox ticket SHALL require its own explicit review bound to exact ticket data, current evidence and plan version before any HTTP POST.

#### Scenario: Unreviewed request
- **WHEN** a ticket execution is requested without explicit ticket review
- **THEN** it is denied and sandbox POST count remains zero.

#### Scenario: Approved local ticket
- **WHEN** a ticket preview is reviewed and unchanged, then executed with a new key
- **THEN** one loopback HTTP POST creates a retrievable ticket.

#### Scenario: Replay and uncertain outcome
- **WHEN** the same key is replayed or POST times out after possible success
- **THEN** the server returns the same ticket or reconciles by key before retry, with no duplicate ticket.

#### Scenario: Stale review or prohibited target
- **WHEN** ticket arguments, plan, evidence, or policy state change, or a non-loopback target is configured
- **THEN** execution is denied and no external HTTP POST is made.
