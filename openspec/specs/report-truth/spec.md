# report-truth

> 정식 스펙 — 2026-12-28 `changes/runtime-hardening` 아카이브에서 승격.

## Requirements

- docs/verification.md의 pytest 통과 수와 README.md의 pytest 통과 수는 일치해야 하며, 어긋나면 자동 테스트가 실패한다 (MUST).
- 공개 /evaluation 리포트가 파싱하는 pytest 수치도 같은 원본 문서에서 읽는다 (MUST).
- pyproject.toml의 version과 app/version.py의 APP_VERSION은 일치해야 하며, 어긋나면 자동 테스트가 실패한다 (MUST).
- 확인 시각과 환경을 수치와 함께 갱신해, 오래된 실행 결과를 현재 결과처럼 표시하지 않는다 (MUST).
