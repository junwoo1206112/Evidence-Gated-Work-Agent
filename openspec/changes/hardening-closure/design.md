# hardening-closure 설계 결정

> 작성일: 2026-12-28
> 방법: 남은 리뷰 발견사항에 대해 전문가 A/B/C 교차 반박 인터뷰로 범위를 확정했다.

## 1. 전문가 교차 검증 기록

### 전문가 A — 보안

- 외부 provider `_open`의 redirect 추적은 자격 증명 유출 경로다. 302 응답의 Location에 `Authorization: Bearer`가 그대로 전달된다. 환경 프록시 신뢰도 같은 부류(비인증 프록시로 Bearer 전송). 로컬 모드의 `_DenyRedirect` + `ProxyHandler({})`를 기본 provider로 승격한다.
- `local_sandbox_demo`의 `"testclient"` 허용은 그것을 쓰는 테스트가 없으므로 제거한다. 티켓 싱크는 TestClient 테스트가 있으므로 `allowed_hosts` 파라미터 주입으로 바꾼다.

### 전문가 B — 신뢰성

- redirect는 실패 폐쇄: `_DenyRedirect`가 HTTPError를 일으키면 provider는 UNAVAILABLE(provider_unavailable)로 종결하고 부분 데이터를 HOLD로 만들지 않는다.
- `_open`을 urlopen→opener로 바꾸면 `urllib.request.urlopen`을 패치하던 테스트 6곳(test_llm_proposal 3, test_llm_failure_cases 3)이 깨진다. 새 봉합 `urllib.request.OpenerDirector.open`으로 갱신한다.
- 이미지는 앱이 실제로 읽는 파일만 싣는다: `data/public_corpus/documents.json`, `docs/verification.md`, `evals/results.json`, 그리고 `/evaluation`이 ablation 표를 파싱하는 `docs/retrieval-ablation.md`. 빌드 뒤 ablation 행이 살아있는지 검증한다.
- 새 라우트 테스트는 진짜 루프백 소켓(uvicorn 127.0.0.1)만 사용한다. "testclient" 예외를 다른 주소로 재발명하지 않는다.

### 전문가 C — 품질·프로세스·진실

- 완료된 세 변경(runtime-hardening, service-modularity, runtime-surface-consistency)을 `openspec/specs/<capability>/spec.md` 정식 베이스라인으로 승격하고 `openspec/changes/archive/<id>/`로 이동한다. 아카이브 무결성을 테스트로 고정한다: 모든 델타 요구사항이 정식 스펙에 존재, 아카이브 tasks에 미완료 체크박스 없음.
- webm 안내 태스크의 산출물(실행 안내 문서화)은 완료 상태로 기록한다. 이전 변경의 아카이브 조건이 그것으로 성립한다.
- 이미지 슬리밍으로 런타임 이미지에서 연구 로그·데모 영상이 빠진다. 배포 표면이 "저장소 문서는 이미지 내용이 아니다" 원칙을 따른다.

### 교차 검증 합의

① 기본 provider 전송 경화 + 실패 폐쇄 + 테스트 봉합 갱신, ② testclient 제거·주입화 + 진짜 루프백 라우트 테스트, ③ 이미지 내용 = 런타임 읽기 파일 4종 + 빌드 검증, ④ 세 변경 아카이브 + 무결성 테스트 + README 트리 갱신.

## 2. 기술 결정

1. **opener 승격**: `_DenyRedirect`를 기본 provider 클래스 앞으로 옮기고 `OpenAICompatibleProposalProvider.__init__`에서 `build_opener(ProxyHandler({}), _DenyRedirect())`를 만든다. `_open`은 `self._opener.open(request_obj, timeout=self._timeout)`. 로컬 서브클래스의 중복 opener 생성은 제거하고 엔드포인트 검증·키 제거만 유지한다.
2. **테스트 봉합**: urlopen 패치 6곳을 `urllib.request.OpenerDirector.open` 패치로 바꾼다. 서명은 `(opener, request, timeout=None)`로 통일한다.
3. **전송 안전 테스트**: 실제 ThreadingHTTPServer 루프백으로 (a) 302 응답 시 요청이 1회만 도착하고 Authorization이 어느 origin에도 재전송되지 않으며 UNAVAILABLE로 종결, (b) `HTTP_PROXY`를 가짜로 지정해도 직접 연결이 성공.
4. **티켓 싱크**: `create_app(allowed_hosts: frozenset[str] = frozenset())` — 미들웨어는 loopback ∪ allowed_hosts. TestClient 테스트만 `{"testclient"}`를 주입한다.
5. **샌드박스 데모**: `"testclient"` 제거. 라우트 테스트는 uvicorn 루프백 서버로 409 매핑(미승인 run·존재하지 않는 run)을 검증한다. 전체 happy path는 bridge 단위 테스트와 체크인 증거 아티팩트가 이미 다룬다.
6. **이미지 내용**: `COPY data/public_corpus`, `COPY docs/verification.md docs/retrieval-ablation.md`, `COPY evals/results.json` — 런타임이 읽지 않는 결과 쌍 results.md·연구 로그·영상은 이미지에서 제외. 빌드 후 `/health`·`/docs/verification`·`/api/evaluation-report`(ablation 행 포함) 재검증.
7. **아카이브 규약**: `openspec/specs/<capability>/spec.md`에 `## Requirements`로 요구사항을 이전하고 변경 폴더는 `openspec/changes/archive/<id>/`로 `git mv`한다. 무결성 테스트(test_openspec_archive.py)가 델타↔정식 스펙 일치와 tasks 완료 상태를 고정한다.

## 3. 거부한 대안

- **urlopen 유지 + redirect 수동 검사**: urlopen은 프록시·redirect 정책을 기본 opener에서 상속받아 외부에서 끊을 수 없다. opener만이 결정적 제어를 제공한다.
- **"testclient"를 환경변수 뒤에 숨김**: `EGWA_TEST_MODE=1` 같은 스위치는 같은 백도어를 설정 뒤로 옮길 뿐이다. 테스트 주입 파라미터가 출하 코드를 깨끗하게 유지한다.
- **이미지에 results.md 포함**: 앱이 읽지 않는 파일이다. "읽는 것만 싣는다" 원칙을 우선하고 README/문서가 산출물을 안내한다.
- **본 변경의 델타 즉시 아카이브**: 아카이브는 출하 완료 이후의 수명주기 단계다. 이번에는 이전 세 변경만 승격하고 이 변경의 델타는 검증 완료 시점까지 변경 폴더에 둔다.
