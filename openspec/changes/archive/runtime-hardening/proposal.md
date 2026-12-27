# 런타임 경화와 보고 사실성

공개 배포(render.yaml, `EGWA_TRUST_PROXY=1`)에서 좌측 X-Forwarded-For 홉을 클라이언트 키로 신뢰하면, 공격자가 임의 좌측 값을 회전해 분당 요청 제한을 우회하고 추적 버킷을 무한히 늘릴 수 있다. 승인·실행 경로의 `plan_json`이 손상되면 409 차단이 아니라 500 내부 오류가 발생하며, EXECUTING 복구와 LLM inflight claim 정리가 프로세스 재시작 때만 일어나 장기 실행 서버에서는 영원히 일어나지 않는다. 공개 `/evaluation` 페이지가 파싱하는 `docs/verification.md`의 pytest 수치가 실제와 어긋나 있다.

이 변경은 다음을 요구한다 (MUST): 신뢰 프록시가 관측해 추가한 가장 오른쪽 홉만 버킷 키로 사용하고 만료 항목을 주기 회수로 제거하는 rate limit, 손상된 `plan_json`의 409 `E_PLAN_HASH_MISMATCH` 종결, 프로세스 수명 중 주기 reconcile 루프와 만료 LLM inflight claim 회수, 검증 문서·README 수치의 일관성 테스트, ruff 오류 정리와 CI lint 단계 추가.

WorkflowService 분해, `*_shadow.py` 모듈 재배치, Docker 이미지 중복 제거, 의존성 핀닝, 외부 LLM redirect 차단은 이 변경의 범위가 아니다. 별도 변경으로 진행한다.
