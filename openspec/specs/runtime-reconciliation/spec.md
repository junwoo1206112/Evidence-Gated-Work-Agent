# runtime-reconciliation

> 정식 스펙 — 2026-12-28 `changes/runtime-hardening` 아카이브에서 승격.

## Requirements

- 프로세스 수명 중 EXECUTING·RETRYING 상태가 cutoff보다 오래된 run을 주기적으로 FAILED로 종결하고 RECONCILED_INTERRUPTED 감사 이벤트를 남긴다. 시작 시 복구만으로 끝내지 않는다 (MUST).
- 시작 시각이 LLM 타임아웃의 2배보다 오래된 llm_proposal_inflight claim은 주기 회수에서 삭제되어, 해당 run의 LLM 제안 재요청이 E_LLM_IN_FLIGHT로 영구히 막히지 않는다 (MUST).
- 회수된 claim 뒤 늦게 도착한 이전 요청은 기존 claim_token 소유권 검증으로 결과를 저장하지 않는다 (MUST).
- 주기 회수는 설정 값으로 끌 수 있다 (MAY).
- 회수가 계획·승인·실행 권한을 부여하거나 감사 이력을 건너뛰지 않는다 (MUST NOT).