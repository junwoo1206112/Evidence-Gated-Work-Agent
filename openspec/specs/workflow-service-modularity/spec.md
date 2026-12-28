# workflow-service-modularity

> 정식 스펙 — 2026-12-28 `changes/service-modularity` 아카이브에서 승격.

## Requirements

- WorkflowService의 공개 메서드 표면(create_run, get_run, decide, execute, request_llm_proposal, save_conflict_review, save_question_review, reconcile_stale_runs, reconcile_stale_llm_claims)은 변경하지 않는다 (MUST).
- 순수 매핑(run_records), 커넥션 스코프 SQL(run_store), 직렬화 도우미(serialization), 복구 정책(run_recovery)은 별도 모듈로 추출한다 (MUST).
- 추출 모듈은 `app.services.workflow`를 임포트하지 않는다. 순환 의존을 만들지 않는다 (MUST NOT).
- 추출은 순수 코드 이동이다: SQL 문자열, 연산 순서, 오류 코드·상태를 변경하지 않는다 (MUST). 위치 기반 `INSERT INTO conflict_reviews`만 열 이름 명시로 교체한다 (MUST).
- 상태 전이의 CAS 검사(UPDATE ... WHERE status = ? + rowcount)와 STATE_TRANSITION 감사 이벤트는 추출 후에도 동일하게 동작한다 (MUST).
- 테스트가 사용하는 private 헬퍼(_iso, _transition, _load_*, _save_llm_proposal, _attempt)는 facade에서 위임으로 유지한다 (MUST).
