# 검증 기록

> 실행일: 2026-12-28 (runtime-hardening·service-modularity·runtime-surface-consistency·hardening-closure 변경 후 전체 재검증)  
> 최초 작성: 2026-11-17  
> 환경: Windows, Python 3.12.10, Docker 29.9.3 (Desktop Linux engine)  
> 테스트/평가는 네트워크·API 키 없이 실행된다. Playwright 브라우저 설치와 Docker 이미지 빌드는 최초 1회 네트워크를 사용했다.

## 1. 테스트

```powershell
python -m pytest -o addopts="" -p no:cacheprovider
```

```text
323 passed (약 38초)
```

구성 (주요 파일; 전체 목록은 `python -m pytest --collect-only -q`로 확인한다):

| 파일 | 테스트 수 | 성격 |
|---|---:|---|
| `test_api_flows.py` | 35 | EG-01~14 + 409/보안/멱등/변조/손상 계획 차단 |
| `test_gate.py` | 22 | 점수/URL/발췌/유효기간/상충/중복 |
| `test_corpus.py` | 15 | 출처 등급/URL/발췌/정책 메타 |
| `test_retrieval.py` | 11 | 조사 제거/점수/도달성/도메인 외 |
| `test_database.py` | 9 | schema/trigger/hash chain/rollback/reconcile |
| `test_planner.py` | 10 | GatePass/구조/hash/NFC/max_attempts |
| `test_ui.py` | 10 | 고지/프리셋/XSS/라벨/threshold |
| `test_docs.py` | 11 | README/해시/문서 수치 일관성/비밀정보 |
| `test_executor.py` | 7 | mock allowlist/실패 모드 |
| `test_health.py` | 7 | 200/503/schema/헤더/OpenAPI |
| `test_state_machine.py` | 5 | 명시적 전이 행렬 |
| `test_limits.py` | 5 | 413/429/chunked/XFF rightmost/회수 스윕 |
| `test_llm_concurrency.py` | 11 | 동시 제안/claim 소유권/재시작 회수 |
| `test_concurrency.py` | 4 | 동시 실행/승인/감사 seq |
| `test_evals.py` | 5 | 14/14 및 결과 계약 |
| `test_config.py` | 2 | 설정 hash/기본 임계값 |
| `test_evaluation_report.py` | 5 | 평가 리포트 API·화면·손상 파일 안전 처리 |
| `test_runtime_reconciliation.py` | 3 | 만료 LLM claim 회수/재시도/소유권 거부 |
| `test_packaging.py` | 6 | 런타임 패키지 shadow 부재·역수입 금지·facade 표면·README 트리 |
| `test_review_gating.py` | 8 | 승인 대기 외 상태의 검토 저장 409 거절 |
| `test_paths.py` | 4 | EGWA_REPO_ROOT 오버라이드·소스 폴백·공백 처리 |
| `test_llm_external_hardening.py` | 2 | 실소켓 redirect 차단·Authorization 미전달·환경 프록시 무시 |
| `test_local_sandbox_routes.py` | 3 | uvicorn 루프백으로 샌드박스 데모 라우트 404·409 매핑 |
| `test_openspec_archive.py` | 5 | 아카이브 승격 무결성·미완료 태스크 부재·정식 스펙 추적 |

## 2. 고정 평가

```powershell
python -m evals.run_evals
```

```text
14/14 passed
```

| 구분 | 통과 |
|---|---:|
| dev | 8/8 |
| holdout | 6/6 |

산출물: `evals/results.json`, `evals/results.md`. 코퍼스 SHA-256과 게이트 설정 hash가 결과에 고정된다.

## 3. 검색 ablation

```powershell
python scripts/ablation.py
```

| 변형 | Recall@3 | MRR@3 |
|---|---:|---:|
| word_exact | 0.861 | 0.852 |
| particle | 0.972 | 0.963 |
| particle+bigram (current) | 1.000 | 1.000 |

18질의 micro-ablation이며 벤치마크가 아니다. 상세는 `docs/retrieval-ablation.md`.

## 4. 브라우저 E2E

```powershell
python -m playwright install chromium
python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8020
$env:EGWA_BASE_URL="http://127.0.0.1:8020"; python scripts/e2e_browser.py
```

결과:

```text
browser e2e passed
```

검증한 DOM 흐름:

1. `① 충분 근거` 클릭 → `승인 대기` 표시
2. 승인 패널의 `승인 전 실행 시도 (409 확인)` 클릭 → `E_STATE_CONFLICT · HTTP 409` 표시, executions 0
3. `승인` 클릭 → `승인됨`
4. `모의 실행` 클릭 → `모의 실행 완료`, attempt 1건
5. `같은 키로 재요청 (멱등 확인)` 클릭 → 기존 결과 반환, `replayed` 안내

산출물: `docs/demo-approval-409.png`, `docs/demo-execution.png`.

## 5. Docker E2E

```powershell
$env:EGWA_PORT="8010"
docker compose up --build -d
```

검증 결과:

| 항목 | 결과 |
|---|---|
| 빌드 | 성공 (`python:3.12-slim`, pip install — app 패키지를 site-packages에 **한 번만** 설치, 이미지에 소스 복사본 없음) |
| 패키지 위치 | `import app` → `/usr/local/lib/python3.12/site-packages/app` (단일 설치 확인) |
| 컨테이너 상태 | `Up ... (healthy)` |
| 사용자 | `uid=10001(appuser)` (non-root) |
| `/health` | HTTP 200, `schema_version=1`, 14문서 |
| `POST /api/runs` (충분) | 201, `PENDING_APPROVAL`, plan 생성 |
| 승인 전 실행 | 409 `E_STATE_CONFLICT` |
| `/docs/verification` | 200, 현재 pytest 수치 포함 (`EGWA_REPO_ROOT=/app` 해석) |
| `/api/evaluation-report` | 200, `report_available=true` (체크인 고정 회귀 결과 포함) |
| `/` `/static/app.js` `/static/styles.css` | 200 |

> 2026-12-28 재검증: `EGWA_PORT=8010`로 빌드·기동했다. 이미지에서 `/evaluation`이 results_missing으로 퇴화하던 문제를 제거했고, 런타임이 읽는 파일(코퍼스·verification.md·retrieval-ablation.md·results.json)만 싣도록 슬리밍했다(연구 로그·데모 영상 제외).

> 호스트 8000 포트가 다른 로컬 서비스와 충돌해 `EGWA_PORT=8010`으로 검증했다. `docker-compose.yml`은 기본 8000이며 `EGWA_PORT`로 덮어쓸 수 있다.

종료:

```powershell
docker compose down
```

## 6. 오프라인·보안 검증

- `test_no_network_calls_during_full_flow`: outbound `connect`/`connect_ex`/`create_connection`을 막고 전체 흐름 통과.
- `test_approval_and_execution_do_not_rerun_retrieval`: 승인·실행 중 retriever 호출 금지.
- `test_docs.py::test_no_secret_material_in_public_files`: `sk-*`, `AKIA*`, private key, `LAW_API_OC` 환경변수 대입, `api_key=` 패턴 부재.
- CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store`.
- 이메일·전화번호·주민번호·지시 우회·`<script>` 입력은 422로 거부되고 run이 생성되지 않음.

## 7. 실행하지 못한 것 / 주장하지 않는 것

| 항목 | 상태 | 이유 |
|---|---|---|
| Render Free 라이브 배포 | 완료 | https://evidence-gated-work-agent.onrender.com/ — `/health` 200, 충분 근거·승인 전 409·승인 뒤 mock 실행·근거 부족 차단을 공개 URL에서 확인 |
| GitHub push / commit | 완료 | `adce011 feat: evidence-gated work agent 초기 구현`을 `main`에 푸시했고 GitHub Actions `verify` 성공 |
| 실제 조달/메일/결재/파일 실행 | 없음(의도) | mock executor만 존재 |
| LLM/RAG 품질 수치 | 없음(의도) | 결정론 계약 회귀만 평가 |
| SQLite 영속 감사 | 없음(의도) | Render/Compose 모두 ephemeral, volume 미사용 |
| 실제 신원 인증 | 없음(의도) | `demo-reviewer` 고정, 공개 데모 한계 |

## 8. 재현 순서

```powershell
python -m pip install -e ".[dev]"
python -m pytest -o addopts="" -p no:cacheprovider
python -m evals.run_evals
python scripts/ablation.py
python -m uvicorn app.main:create_app --factory --reload
# http://127.0.0.1:8000
```

Docker:

```powershell
docker compose up --build -d
# http://127.0.0.1:8000/health
# 8000 충돌 시: $env:EGWA_PORT="8010"; docker compose up -d
```
