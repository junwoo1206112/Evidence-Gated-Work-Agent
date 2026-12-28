# review-state-gating

> 정식 스펙 — 2026-12-28 `changes/runtime-surface-consistency` 아카이브에서 승격.

## Requirements

- 상충 검토와 질문 검토의 저장 API는 PENDING_APPROVAL 상태의 run에서만 기록을 허용한다 (MUST).
- 그 외 모든 상태에서 저장을 시도하면 409 상태 충돌로 거절한다 (MUST).
- 두 API의 거절 오류 코드·안내 문구는 동일한 규칙을 나타내야 한다 (MUST).
- 검토 기록이 계획·승인·실행 권한을 부여하지 않는다는 기존 계약은 유지된다 (MUST NOT).
- 기존 정상 경로(PENDING_APPROVAL에서의 검토 저장·복원)는 동작을 유지한다 (MUST).
