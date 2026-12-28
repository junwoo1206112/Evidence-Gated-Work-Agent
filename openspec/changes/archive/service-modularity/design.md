# service-modularity 설계 결정

> 작성일: 2026-12-28
> 방법: workflow.py 전수 열람 뒤 전문가 A/B/C 교차 반박 인터뷰로 분해 경계를 확정했다.

## 1. 전문가 교차 검증 기록

### 전문가 A — 아키텍처

- 분해는 의존 방향을 따른다: `serialization`(순수 함수) ← `run_records`(순수 매핑·뷰) ← `run_store`(커넥션 스코프 SQL) ← `run_recovery`(복구 정책). 하위 모듈은 상위를 임포트하지 않는다.
- 권한 핵심은 분리를 만들지 않는다. `create_run`, `decide`, `execute`, `_revalidate_for_action`, 검토 게이트, LLM 조율은 409 차단 계약의 결정 경로다. 파일마다 흩으면 감사 가능성이 나빠진다. workflow.py에 남긴다.
- 테스트가 이미 사용하는 private 표면(`_iso`, `_transition`, `_load_evidence`, `_save_llm_proposal`, `_attempt`)은 facade의 위임 shim으로 유지해 테스트 계약을 그대로 둔다.

### 전문가 B — 신뢰성

- 이동은 순수 코드 이동이어야 한다: 같은 SQL 문자열, 같은 연산 순서, 같은 오류 코드. 294개 테스트와 고정 평가 14/14, 감사 hash chain 불변식이 심판이다.
- 유일하게 섞는 허용 예외: `INSERT INTO conflict_reviews VALUES (?,?,?,?)` 위치 기반 삽입에 열 이름을 명시한다. 현재 스키마에서 결과가 동일하고, 스키마 재배열 시 조용한 데이터 오염을 막는 잠재 결함 수정이다.
- `reconcile` 두 함수는 시작 시·주기 루프 양쪽에서 호출되므로 모듈 함수로 추출해도 호출 지점(main.py lifespan)은 facade 메서드를 그대로 쓰게 유지한다.

### 전문가 C — 품질·프로세스

- Docker 이미지 이중 설치 제거는 `evaluation_report.py`·`pages.py`·`config.py`의 저장소 상대 경로(`Path(__file__).parents[2]`) 문제와 묶인 동작 변경이다. 순수 이동 변경에 넣으면 심판이 이동 검증과 동작 검증을 구분하지 못한다. 별도 변경으로 분리한다.
- 구조 불변식 자체를 테스트로 고정한다: (1) `app/` 아래 `*_shadow.py` 부재, (2) 지원 모듈이 `app.services.workflow`를 임포트하지 않음(순환 금지), (3) `evals.shadow` 패키지 임포트 가능, (4) facade 공개 메서드 존재.
- README 구조 트리가 실제 파일 구조와 어긋나면 안 된다. services 목록, `evals/shadow/`, openspec 변경 목록을 함께 갱신한다.

### 교차 검증 합의

의존 방향 4모듈 추출 + facade 유지, shadow 10개 `evals/shadow/` 이동, 위치 기반 INSERT 열 이름 명시, 구조 계약 테스트 추가, README 트리 갱신. Docker·경로 개선과 검토 상태 필터는 후속 변경.

## 2. 모듈 경계

```text
app/services/serialization.py   iso(value), safe_json(value, default) — 순수 함수
app/services/run_records.py     row_to_* 매핑, *_dict 뷰 — sqlite3.Row↔레코드, DB·설정 의존 없음
app/services/run_store.py       transition, append_event, insert_*, load_* — 커넥션 스코프 SQL
app/services/run_recovery.py    reconcile_stale_runs, reconcile_stale_llm_claims — 복구 정책
app/services/workflow.py        권한 핵심 + facade (공개 API·private shim 불변)
```

- `run_store.transition`은 CAS `UPDATE ... WHERE status = ?` + rowcount 검사와 STATE_TRANSITION 감사 이벤트를 원문 그대로 옮긴다.
- `run_recovery`는 db·audit·settings를 인자로 받아 run_store를 사용한다. workflow를 임포트하지 않는다.
- `run_records`는 `AuditLog.payload`와 도메인 모델만 사용한다.

## 3. 진단 패키징

- 10개 `*_shadow.py`를 `app/services/`에서 `evals/shadow/`로 이동한다. `evals/__init__.py`가 이미 있으므로 패키지 임포트가 성립한다.
- 임포터 갱신 대상: tests 10여 개 파일, scripts 5개 파일(`from app.services.X_shadow import` → `from evals.shadow.X_shadow import`).
- `pyproject.toml`의 `packages`는 app 계열만 담고 있어 런타임 설치에서 shadow 모듈이 사라진다. CI·로컬은 저장소 루트에서 임포트하므로 그대로 작동한다.

## 4. 거부한 대안

- **단계별 서비스 분할(create/approve/execute 각 파일)**: 권한 계약이 흩어져 감사 가능성이 나빠진다. 핵심은 하나의 파일에.
- **Docker 이중 설치 즉시 제거**: 저장소 상대 경로 해결 없이 제거하면 `/docs/verification`·`/evaluation`이 site-packages 기준 경로를 찾는다. 동작 변경이라 별도 변경으로.
- **검토 상태 필터 수정 포함**: 동작 변경이다. 구조 이동 변경과 심판을 공유하지 않는다.
