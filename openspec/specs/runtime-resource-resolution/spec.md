# runtime-resource-resolution

> 정식 스펙 — 2026-12-28 `changes/runtime-surface-consistency` 아카이브에서 승격.

## Requirements

- 저장소 상대 리소스(코퍼스 기본 경로, docs/verification.md, evals 회귀 결과)의 기준 경로는 EGWA_REPO_ROOT 환경변수로 명시적으로 지정할 수 있어야 한다 (MUST).
- EGWA_REPO_ROOT를 설정하지 않으면 소스 체크아웃 기준(app 패키지의 상위 디렉터리)으로 결정하고, 이는 기존 로컬·Render 배포 동작과 동일해야 한다 (MUST).
- 컨테이너 이미지에 런타임 패키지(app)는 한 번만 존재해야 한다. 소스 복사본이 설치된 패키지를 가리지 않는다 (MUST NOT).
- 이미지의 /evaluation 화면은 체크인된 고정 회귀 결과를 읽을 수 있어야 하며 results_missing으로 퇴화하지 않는다 (MUST).
- 경로 해석 변경은 게이트·승인·실행 권한과 감사 이력 계약을 변경하지 않는다 (MUST).
