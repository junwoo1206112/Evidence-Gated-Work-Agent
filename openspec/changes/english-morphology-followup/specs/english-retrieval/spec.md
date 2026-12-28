## ADDED Requirements

### Requirement: Separate development and independent evidence
The English morphology experiment SHALL label the known 26 questions as development diagnostics and SHALL pin non-overlapping public questions, source documents, gold pages, and hashes before independent evaluation.

#### Scenario: No independent data is available
Given no pinned non-overlapping evaluation set, when the candidate is reported, then no independent performance claim is made.

### Requirement: Preserve existing retrieval hits
The candidate MUST preserve all previously correct evidence-page hits and MUST keep the product default path unchanged.

#### Scenario: An existing hit regresses
Given a baseline hit is absent from the candidate top ten, when the candidate is audited, then promotion is rejected and the regression is reported.

### Requirement: Morphology remains an opt-in diagnostic
The retriever MUST require English lexical mode for English morphology mode and MUST preserve the default result exactly. It MUST exclude digits, uppercase acronyms, and title-case names from morphological matching.

#### Scenario: Candidate switch is disabled
Given the same corpus and query, when the default retriever is used, then results and scores match the pre-candidate baseline.
