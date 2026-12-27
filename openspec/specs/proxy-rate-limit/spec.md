# proxy-rate-limit

> 정식 스펙 — 2026-12-28 `changes/runtime-hardening` 아카이브에서 승격.

## Requirements

- trust_proxy_headers가 활성화된 경우 X-Forwarded-For에서 신뢰 프록시가 관측해 추가한 가장 오른쪽 비어 있지 않은 홉만 클라이언트 키로 사용한다. 클라이언트가 공급할 수 있는 좌측 값을 키로 신뢰하지 않는다 (MUST NOT).
- 이미 소진된 버킷을 좌측 가짜 홉 추가로 우회할 수 없다 (MUST NOT).
- 분당 창 밖의 항목은 주기 회수에서 제거되고 빈 버킷은 추적 테이블에서 삭제되어, 추적 메모리가 창 내 요청량에 비례해야 하며 무한히 늘지 않는다 (MUST).
- 429 응답의 E_RATE_LIMITED 코드·Retry-After 헤더 계약과 rate limit 미적용 경로는 유지한다 (MUST).
