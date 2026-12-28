# diagnostics-packaging

> 정식 스펙 — 2026-12-28 `changes/service-modularity` 아카이브에서 승격.

## Requirements

- `*_shadow.py` 진단 모듈은 런타임 패키지(app/)에 존재하지 않는다 (MUST NOT). 자동 테스트가 이를 검증한다.
- shadow 모듈은 `evals/shadow/` 아래에 위치하고 저장소 루트에서 임포트 가능해야 한다 (MUST).
- shadow 모듈의 결정론적 진단 로직은 이동으로 변경하지 않는다 (MUST).
- shadow 모듈은 게이트·승인·실행 권한에 관여하지 않는다 (MUST NOT).
- README 구조 트리는 실제 파일 구조와 일치해야 한다 (MUST).
