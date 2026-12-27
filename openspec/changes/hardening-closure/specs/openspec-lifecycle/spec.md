## 요구사항

- 완료된 OpenSpec 변경은 openspec/specs/<capability>/spec.md 정식 베이스라인으로 승격되고 openspec/changes/archive/로 이동한다 (MUST).
- 정식 스펙은 아카이브된 델타의 요구사항 문구를 변경 없이 포함한다 (MUST).
- 아카이브된 변경의 tasks.md에 미완료 항목이 남으면 안 된다 (MUST NOT).
- 아카이브 무결성(델타↔정식 스펙 일치, tasks 완료)은 자동 테스트로 검증한다 (MUST).
- 진행 중인 변경은 archive가 아니라 openspec/changes/에 둔다 (MUST).
