# runtime-hardening 설계 결정

> 작성일: 2026-12-28
> 방법: 소스 검증된 발견 사항에 대해 전문가 A/B/C 교차 반박 인터뷰를 진행하고, 3인 합의 항목만 구현 범위로 채택했다.

## 1. 전문가 교차 검증 기록

### 전문가 A — 보안·배포

- `app/main.py`의 `_client_key`는 X-Forwarded-For의 좌측 첫 값을 키로 쓴다. 신뢰 프록시는 관측한 주소를 체인 오른쪽 끝에 추가하므로, 좌측 값은 공격자가 공급한 것이다. 임의 좌측 값을 회전하면 분당 제한을 우회하고 `_hits`가 무한히 늘어난다. Render 배포가 `EGWA_TRUST_PROXY=1`이므로 공개 표면의 실질 취약점이다.
- 기존 `test_proxy_header_rate_limit_uses_forwarded_client`는 "right-most가 신뢰 프록시"라는 잘못된 해석을 주석과 계약으로 굳혔다. 수정 시 테스트도 함께 재작성해야 한다.
- 승인·실행 경로의 `json.loads(plan.plan_json)`(`workflow.py` 2곳)은 `JSONDecodeError`를 잡지 않아 500 `E_INTERNAL`을 낸다. 손상 계획은 409 `E_PLAN_HASH_MISMATCH`로 차단하는 게 기존 계약(GET 경로의 `integrity_warning`)과 일치한다.

### 전문가 B — 신뢰성·동시성

- rightmost 홉 변경은 정상 사용자에게 무해하다. 단일 신뢰 프록시에서 프록시가 추가한 오른쪽 끝 값이 곧 프록시가 관측한 실제 클라이언트 주소다.
- EXECUTING 복구(`reconcile_stale_runs`)와 LLM inflight claim 정리가 시작 시에만 존재한다. 장기 실행 프로세스에서는 stuck run이 영구히 남는다. 런타임 주기 루프가 필요하다.
- 만료 LLM claim 회수의 안전성 근거: `_save_llm_proposal`은 claim_token 소유권을 다시 검사하므로(회수 뒤 늦게 도착한 좀비 쓰기자는 `E_LLM_CLAIM_LOST`로 실패), claim 삭제는 이중 실행을 만들지 않는다. provider 호출은 `llm_timeout_seconds` 이내에 반드시 끝나므로 2배 cutoff를 지난 claim은 프로세스가 claim과 finally 삭제 사이에서 죽은 것만 해당한다.

### 전문가 C — 품질·프로세스·문서

- 가장 위험한 건 보고 사실성이다. 공개 `/evaluation`이 stale `docs/verification.md`(156 passed)를 실시간 파싱하고 README는 279, `test_docs.py`는 279을 고정한다 — 신뢰 게이트 프로젝트가 자기 검증 수치를 세 개 값 중 하나로 보여주는 모순. 수치를 갱신하고 문서 간 일관성을 테스트로 고정해야 한다.
- 대규모 구조 리팩터링(WorkflowService 분해, shadow 모듈 이동)은 이번 변경에서 제외한다. 285개 테스트 위험 대비 이번 검증 사이클의 이득이 크지 않고, 검증된 픽스의 회귀 위험을 최소로 유지해야 한다.

### 교차 검증 합의

P1 XFF rightmost-untrusted-hop + 만료 버킷 주기 회수, P2 손상 `plan_json` 409 종결, P3 런타임 reconcile 루프 + 만료 LLM claim 회수, P4 문서 수치 일관성 고정, P5 린트·CI·죽은 코드 정리. 분해·재배치는 후속 변경으로 기록만 남긴다.

## 2. 기술 결정

1. **rightmost-untrusted-hop**: 신뢰 프록시 수를 설정하지 않고 오른쪽 끝 값만 쓴다. 다단 프록시 체인에서는 관측 주소가 앞 홉일 수 있지만, 이 저장소의 배포(Render 단일 프록시)에서 오른쪽 끝이 실제 클라이언트다. 좌측 값을 신뢰하는 현행 동작보다 모든 시나리오에서 안전하다.
2. **만료 회수 스윕**: 기존 정리는 빈 버킷만 10,000 초과 때 제거했다. 만료 항목을 갖고 재접근되지 않는 버킷은 영원히 남는다. 주기(기본 60초)마다 전체 버킷에서 창 밖 항목을 제거하고 빈 버킷을 삭제한다.
3. **손상 `plan_json` 처리**: 승인·실행 2곳에서 `JSONDecodeError`를 잡아 `E_PLAN_HASH_MISMATCH` 409로 바꾼다. `from None`으로 원인 예외를 숨기지 않고 로그 대상을 유지한다.
4. **런타임 reconcile 루프**: lifespan에서 `asyncio` 태스크로 주기(기본 60초, `EGWA_RECONCILE_INTERVAL_SECONDS`로 조정, 0이면 비활성)마다 `reconcile_stale_runs`과 만료 claim 회수를 `asyncio.to_thread`로 실행한다. 기존 시작 시 복구는 유지한다. 복구 CAS·상태 재검사 로직은 기존 구현을 그대로 재사용한다.
5. **claim 회수 cutoff**: `llm_timeout_seconds * 2`. 토큰 소유권 검증이 좀비 쓰기를 차단하므로 조기 회수의 실패 모드는 `E_LLM_CLAIM_LOST` 저장 거부뿐이다(실패 안전 방향).
6. **문서 일관성**: 최종 pytest 결과로 `docs/verification.md`과 README을 함께 갱신하고, `test_docs.py`가 두 문서의 passed 수치 일치와 `pyproject.toml` version == `APP_VERSION` 일치를 검증하게 한다.
7. **`db.read()` 종결**: 읽기 트랜잭션을 ROLLBACK으로 닫는다. 읽기가 COMMIT을 내는 것은 의미적으로 잘못된 종결이다.

## 3. 거부한 대안

- **좌측 홉 유지 + 프록시 수 설정**: 배포가 단일 프록시로 고정되어 있어 설정 표면만 늘리고, 잘못 설정 시 우회가 재현된다.
- **WorkflowService 즉시 분해**: 높은 회귀 위험, 후속 변경으로 분리.
- **evaluation_report가 verification.md 파싱 중단**: 파식 대신 리포트 생성 시각을 넣는 방안은 수치와 실제 실행의 연결을 잃는다. 갱신 절차를 테스트로 강제하는 쪽이 진실 원본을 하나로 유지한다.
- **실행 중 EXPUNGED 버킷 경로의 ASGI 태스크 강제 중단(BodySizeLimitMiddleware)**: 시작 후 예외 삼킴은 실제 도달 불가능 경로에 가깝고, 강제 중단은 정상 흐름에 영향을 줄 수 있다. 후속 검증 후 별도 처리한다.
