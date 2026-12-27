# 서비스 모듈화와 진단 패키징

`app/services/workflow.py`가 약 1,578줄로 성장해 요청 검증, 생성, 조회, 두 개의 사람 검토, 승인, 실행·재시도, LLM 제안 조율, 재검증, 복구, 모든 SQL 행 매핑을 한 클래스에 담고 있다. 권한 핵심(생성·승인·실행·재검증)은 한 곳에서 감사 가능해야 하지만, 매핑·SQL 헬퍼·복구는 그렇지 않다. 또한 10개 `*_shadow.py` 진단 모듈이 런타임 패키지 `app.services`에 남아 `pip install .`로 배포 이미지에까지 설치된다.

이 변경은 순수 구조 이동만 수행한다 (MUST): `serialization`·`run_records`·`run_store`·`run_recovery` 모듈을 의존 방향에 따라 추출하고 `WorkflowService`를 공개 API가 불변인 facade로 유지한다. shadow 모듈을 `evals/shadow/`로 옮겨 런타임 패키지에서 제외한다. 구조 불변식 자체를 테스트로 고정한다.

Docker 이미지의 pip/COPY 이중 설치 제거와 저장소 상대 리소스 경로 개선은 동작 변경이므로 이 변경의 범위가 아니다. 검토 상태 필터의 불일치(`EVIDENCE_INSUFFICIENT`·`FAILED` run에 대한 검토 허용)도 동작 변경이라 별도로 다룬다.
