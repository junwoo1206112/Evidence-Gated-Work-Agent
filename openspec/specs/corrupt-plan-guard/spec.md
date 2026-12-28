# corrupt-plan-guard

> 정식 스펙 — 2026-12-28 `changes/runtime-hardening` 아카이브에서 승격.

## Requirements

- 저장된 plan_json을 해석할 수 없을 때 승인·실행 API는 E_PLAN_HASH_MISMATCH 409로 거절한다. 500 E_INTERNAL을 반환하지 않는다 (MUST NOT).
- 해석 불가능한 계획으로는 승인·실행 레코드를 만들지 않는다 (MUST NOT).
- GET 상세 응답의 integrity_warning 표시 계약은 그대로 유지한다 (MUST).
- 실행·LLM 제안 경로의 기존 hash·상태 재검증 순서는 변경하지 않는다 (MUST).
