# Evidence-Gated Work Agent

> **기본 공개 데모는 LLM 없이 결정론적으로 동작하는 근거 게이트 워크플로 프로토타입입니다.** 선택형 LLM 제안 어댑터는 저장소에 포함되어 있으며 기본값은 OFF입니다. 공개 데모의 2026-12-09 확인 시 `/health`는 LLM 비활성 상태를 반환했습니다. 로컬 모델 smoke test와 별도로 외부 유료 API 호출은 미검증이며 고정 평가 결과에 포함하지 않습니다. 검색·계획 품질이나 실제 업무 자동화 성과를 주장하지 않습니다.

공개 행정규칙을 검색해 **근거가 통과해야만** 제한된 계획을 만들고, 사람 승인 뒤에만 결정론적 모의 실행을 수행하는 human-in-the-loop Agent 데모입니다. 핵심은 “계획을 잘 만드는 것”이 아니라 **근거 부족·상충·승인 전 실행을 서버에서 실제로 차단하고 그 이력을 남기는 것**입니다.

> **공개 데모 고지** — 기본 배포는 실제 조달·메일·결재·파일 시스템, LLM·외부 API·임베딩·벡터 DB를 호출하지 않습니다. LLM 모드를 명시적으로 활성화해도 LLM은 공개 근거를 바탕으로 한 **비권한 제안**만 만들며, 계획·승인·실행을 결정하거나 외부 업무를 실행하지 않습니다. 공개 호스팅의 SQLite는 재배포·재시작 시 초기화될 수 있으며 영속 감사 저장소로 주장하지 않습니다.

## 실행 범위와 실제 모델 증거 · 2026-12-15

| 경로 | 실제로 확인한 내용 | 범위 |
|---|---|---|
| 공개 데모 | 결정론 검색·승인·감사·모의 실행 | 기본 LLM **OFF**, 외부 도구 호출 없음 |
| 로컬 모델 | Ollama `qwen2.5:3b` 실제 추론. [새 고정 질문 12건 평가](docs/local-model-challenge-2026-12-15.md): 게이트 기대 판정 11/12, 모델 호출 3건 중 인용 일치 1·보류 2 | 작성자 제작 질문·기존 14문서. 인용 일치는 사실성·질문 전체 충족의 증거가 아님 |
| 도구 실행 | 기본 경로는 멱등 **mock** 실행. 별도 [로컬 티켓 API 증거](docs/local-sandbox-ticket-proof-2026-12-15.md)에서는 실제 loopback HTTP 생성·조회 1건을 확인 | 합성 샌드박스만 사용. 기본 Render·실제 고객 시스템에는 연결되지 않음 |

로컬 재현: Ollama에서 모델을 미리 설치·기동한 뒤 `python scripts/evaluate_local_challenge.py --model qwen2.5:3b --timeout 120`을 실행합니다. [사례별 결과 JSON](evals/local_model_challenge_20261215_results.json), [35초 무음 자막 결과 영상](docs/media/local-model-evidence-walkthrough-20261215.webm), [이전 로컬 모델 검증](docs/optional-llm-proposal.md)을 함께 확인할 수 있습니다. 영상은 저장된 실제 결과를 설명하며 **실시간 추론 화면 녹화는 아닙니다.** 아래 기존 시연 영상도 LLM 장면을 포함하지 않습니다. **14/14는 결정론적 회귀 평가이며 LLM 품질 점수가 아닙니다.**

승인과 실제 샌드박스 HTTP 경계를 함께 재현하려면 `python scripts/run_local_ticket_proof.py --model qwen2.5:3b --acknowledge-demo-review`를 실행합니다. 이 스크립트의 검토는 합성 데모용이며 사람 신원 인증이 아닙니다. [실행 결과](evals/local_ticket_proof_20261215.json)에 모델 digest, 승인 전 차단, 티켓 생성·조회·재호출 결과를 기록했습니다.

🌐 **[라이브 데모 열기](https://evidence-gated-work-agent.onrender.com/)** — Render Free 인스턴스는 유휴 상태 뒤 첫 요청에 초기 지연이 발생할 수 있습니다.

🎬 **[시연 영상 보기](https://github.com/junwoo1206112/Evidence-Gated-Work-Agent/releases/tag/portfolio-demo-v1)** — 근거 게이트, 승인 흐름, 감사 이력을 짧게 확인할 수 있습니다.

[![verify](https://github.com/junwoo1206112/Evidence-Gated-Work-Agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/junwoo1206112/Evidence-Gated-Work-Agent/actions/workflows/ci.yml)

## 20초 요약

| | |
|---|---|
| **문제** | 승인 없는 실행, 근거 없는 계획, 실패 후 추적 불가를 한 흐름에서 막는 Agent 정책이 필요했다. |
| **구현** | 결정론 검색 → evidence gate → 제한 JSON 계획 → 사람 승인 → 멱등 mock 실행 → hash chain 감사 타임라인. |
| **선택형 LLM** | 요청 문장과 게이트 통과 공개 근거 전송 → JSON 제안 → 서버 인용문 확인 → `ACCEPTED` 또는 `HOLD`. 기본 OFF, 권한 없음. |
| **검증** | 결정론적 고정 평가 **14/14**. 별도 조달청 정책 공지 요약 4건·고정 질문 7건의 오프라인 검색 점검은 필수 자료 검색 6/6건(top 3), 무관 자료 11건도 함께 검색됐습니다. 외부 자료의 요약과 정답 표시는 작성자 제작입니다. [독립 데이터 검색 평가](docs/external-retrieval-and-retention-2026-12-15.md)는 KLUE-MRC 20/20 hit@1(사람 작성 문항), FinDartBench 11/14 hit@1(LLM 생성·검증 문항)입니다. [원본 공시 PDF 평가](docs/financebench-original-pdf-evaluation-2026-12-15.md)는 4개 공시·26개 질문 중 근거 페이지 top 10 검색 3/26으로, 긴 영어 문서에서의 한계를 드러냈습니다. 어느 쪽도 Agent 답변·승인 정확도를 측정하지 않습니다. |
| **실행** | `python -m uvicorn app.main:create_app --factory --reload` → `http://127.0.0.1:8000` |

## 기존 두 프로젝트와의 차이

| 항목 | AI WorkPilot | Procurement Rules RAG Copilot | **이 프로젝트** |
|---|---|---|---|
| 중심 증거 | 승인·실행·감사 UI/상태 | 공개 규정 검색·인용·보류 | **근거 게이트가 계획 생성을 통제** |
| LLM/외부 호출 | LLM 어댑터 교체 지점 | 선택적 로컬 LLM·임베딩 | **기본 OFF**; 실제 로컬 모델 소규모 검증, 외부 유료 API 호출 미검증 |
| 실행 | mock 도구 | 답변 생성/보류 | **승인 결속 멱등 mock + 자동 1회 재시도** |
| 데이터 | D1 | 수집 코퍼스 | **체크인된 소형 코퍼스 + 명시적 합성 fixture** |
| 핵심 차단 | 승인 전 실행 409 | 근거 부족 시 답변 보류 | **부족·상충이면 plans/approvals/executions 0행** |
| 감사 | 이벤트 타임라인 | 평가 리포트 | **append-only trigger + hash chain + seq** |

기존 두 저장소는 수정·병합하지 않는다. 각 저장소의 단일 책임과 이력을 유지하고, 이 프로젝트는 그 사이의 **정책 결합부**를 증명한다.

## 2분 데모

로컬에서 승인·실행을 확인하려면 서버를 시작하기 전에 `EGWA_CONFLICT_ANCHOR_KEY`에 32바이트 이상의 비밀값을 설정해야 합니다. 예를 들어 현재 PowerShell 세션에서 다음을 실행합니다. 재시작 후 기존 기록을 확인하려면 안전한 비밀 저장소의 같은 키를 사용하세요. 이 명령은 임시 데모 키이며 Git에 저장하지 않습니다.

```powershell
$env:EGWA_CONFLICT_ANCHOR_KEY = python -c "import secrets; print(secrets.token_hex(32))"
```

키 없이 생성했거나 이전 키로 서명한 요청은 현재 키로 검증되지 않으므로 새 요청을 만들고 다시 검토해야 합니다. 현재 코퍼스에는 미분류 문서가 많아 문서별 검토가 필요하며, HMAC은 데이터베이스 전체를 이전 상태로 되돌리는 공격을 방지하지 못합니다. [운영 조건](docs/conflict-review-deployment-2026-12-07.md)

가장 빠른 확인(Docker):

```powershell
docker compose up --build -d
# http://127.0.0.1:8000
# 8000 포트 충돌 시: $env:EGWA_PORT="8010"; docker compose up -d
```

Python으로 실행:

```powershell
python -m pip install -e ".[dev]"
python -m uvicorn app.main:create_app --factory --reload
# http://127.0.0.1:8000
```

1. **① 충분 근거** — 공개 요약 2건이 통과해 `PENDING_APPROVAL`과 계획이 생성된다.
2. **승인 전 실행 시도 (409 확인)** — 승인 패널 안의 빨간 버튼을 누르면 서버가 `E_STATE_CONFLICT` 409를 반환하고 `executions`는 0행으로 남는다.
3. **상충 검토 → 승인 → 모의 실행** — 검사 후보와 메타데이터 누락 문서를 확인하고 각각 판단·사유를 저장한다. 미확인이 없으면 승인과 mock 실행이 가능하다. 검토자는 실제 인증된 사용자가 아닌 데모 식별자다.
4. **같은 키로 재요청 (멱등 확인)** — 신규 실행 없이 기존 결과가 반환되고 `replayed: true`가 표시된다.
5. **④ 실패 → 자동 재시도** — attempt 1 실패, attempt 2 성공이 타임라인에 남는다.
6. **② 부족 / ③ 상충** — 계획·승인·실행 버튼이 모두 막히고 사유가 표시된다.

| 승인 전 실행 409 (서버 강제) | 승인 후 모의 실행 |
|---|---|
| ![승인 전 실행 409](docs/demo-approval-409.png) | ![승인 후 모의 실행](docs/demo-execution.png) |

> 스크린샷은 Playwright Chromium으로 실제 로컬 서버를 조작해 캡처했다(`scripts/e2e_browser.py`).

전체 API 흐름은 curl로도 재현할 수 있다.

```powershell
$run = Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/runs `
  -ContentType "application/json" `
  -Body '{"request":"시설공사 계약보증금과 지연배상금 기준을 확인해 초안을 작성해줘","demo_mode":"none"}'
$run.run.run_id
$run.gate.public_valid_count
# 승인 전 실행 → 409
Invoke-WebRequest -Method Post "http://127.0.0.1:8000/api/runs/$($run.run.run_id)/executions" `
  -ContentType "application/json" -Body '{"idempotency_key":"demo-key-0001"}'
```

## 검증

```powershell
python -m pytest -o addopts="" -p no:cacheprovider
python -m evals.run_evals
```

| 검증 | 결과 | 산출물 |
|---|---|---|
| pytest | **286 passed / 경고 1개** | 2026-12-15 로컬 전체 회귀; 선택형 LLM은 가짜 provider와 로컬 모의 HTTP 서버로 검사. 실제 로컬 모델 평가는 위 별도 결과 참조 |
| 고정 평가 | **14/14** (dev 8, holdout 6) | `evals/results.json`, `evals/results.md`; 상충 판단은 자동 fixture이며 사람 검토 성능 평가가 아님 |
| 브라우저 E2E | **PASS** (Playwright Chromium) | `docs/demo-approval-409.png`, `docs/demo-execution.png` |
| 코퍼스 | 14문서 (공개 요약 10, 합성 fixture 4) | SHA-256 `9cecefc5…b16a9` |
| 기존 검증 환경 | Python 3.12.10, Windows, 외부 네트워크·API 키 없음 | 2026-11-17 기존 기본 경로; 이후 로컬 모의 HTTP 및 별도 로컬 모델 smoke test는 위 결과와 문서 참고 |

### 평가 리포트

- 앱의 [`/evaluation`](/evaluation) 화면과 [`/api/evaluation-report`](/api/evaluation-report)는 **체크인된 고정 회귀 평가 결과**만 읽어 보여준다. 실행 중 사용자 데이터나 운영 텔레메트리를 집계하지 않는다.
- 리포트는 14개 전체 분모, dev/holdout 분할, 근거 부족·상충 차단, 승인 전·계획 변조 실행 차단, 재시도·멱등 실행 계약과 대표 음성 경로 3개를 표시한다.
- 검색 구성 비교는 동일 14문서·18개 수작업 질의에서 `word_exact` → `particle` → `particle+bigram`을 비교한 소규모 설계 근거다. 일반 RAG·LLM 성능 또는 실제 조달 정확도를 뜻하지 않는다.

평가 케이스: 충분 근거, 부족 근거, 빈 질의, URL 누락, 낮은 점수, 상충, 승인 전 실행, 승인 뒤 실행, 2회 실패, 1회 실패→재시도, 중복 idempotency key, 계획 변조, 중복 승인, 반려.

## 핵심 불변조건 (테스트로 고정)

1. 게이트 미통과 run은 `plans`/`approvals`/`executions` **0행**.
2. 최소 인용은 **서로 다른 공개 문서 2개**이며 합성 fixture는 최소 인용 수에서 제외.
3. 검색 점수는 **절대값**(IDF 가중 coverage + BM25)이며 min-max 정규화를 쓰지 않는다.
4. 인용은 `https` + 허용 호스트 + 본문 부분일치 + **40자 이상** + 유효기간을 통과해야 한다.
5. 상충은 **태그된 `policy_key`/`policy_scope`/`policy_value`** 에서만 탐지한다(일반 의미 모순 탐지 아님).
6. 계획 hash는 NFC·정렬·구분자 고정 canonical JSON이며 **타임스탬프를 포함하지 않는다**. 근거 지문·게이트 설정 hash·코퍼스 hash·`PLAN_CREATED` 감사 앵커에 결속된다.
7. 승인은 계획 hash에 결속되고, 중복 승인은 409.
8. 실행은 `APPROVED` + 승인 기록 + hash 일치 + 근거 재검증을 모두 통과해야 한다. 승인 전 실행은 409.
9. 같은 idempotency key는 기존 결과를 반환하고, 다른 key는 409. 자동 재시도는 **최대 1회**, 2회 실패는 terminal.
10. 감사 이벤트는 `UNIQUE(run_id, seq)` + UPDATE/DELETE trigger + hash chain. 거부 요청도 감사에 남기되 run당 20건으로 상한.
11. SQLite는 연결마다 PRAGMA를 적용하고 `BEGIN IMMEDIATE`로 상태 검사·변경·감사를 한 트랜잭션에 묶는다.
12. 기본 앱·평가는 외부 LLM을 호출하지 않는다. 테스트에는 loopback 모의 HTTP 통신이 포함되며 유료 API는 호출하지 않는다. 선택형 LLM은 명시적으로 활성화했을 때만 provider를 호출한다.

## 선택형 LLM 제안 모드

LLM은 기존 계획자·승인자·실행자가 아닙니다. 먼저 결정론적 검색과 `EvidenceGate`를 통과한 run만 제안을 요청할 수 있고, 서버는 주장 문구가 지정된 각 근거의 전체 발췌와 일치하는지 확인합니다. 모델이 생성한 자유 요약·주의 문구는 표시하지 않습니다. 일치만으로 원문 자체의 사실성이나 전체 문맥이 보장되지는 않으므로 사람이 확인해야 합니다. 형식 오류·알 수 없는 인용·일치하지 않는 문구·제공자 오류는 **`HOLD`** 또는 `UNAVAILABLE`입니다. 이 결과는 `plan_hash`, 승인 가능 여부, 실행 가능 여부를 바꾸지 않습니다.

`local_openai_compatible` 모드는 명시적인 숫자형 loopback 주소만 허용하며 프록시·리다이렉트를 차단하고 API 키를 전송하지 않습니다. `qwen2.5:3b`의 초기 1회는 형식 오류로 HOLD됐고 프롬프트 보강 후 고정된 근거 충분 사례 2건을 각각 2회 호출해 인용 검사에 통과했습니다. 소규모 smoke test로 일반 성능을 뜻하지 않습니다. 상세 설정은 [검증 기록](docs/optional-llm-proposal.md)을 참고하세요.

2026-12-06에는 기존 문서 코퍼스를 공유하는 새 고정 질의 10건을 세 번 평가했습니다. 모델 호출 4건 중 인용 검사 ACCEPTED 3건, HOLD 1건이며 통과를 예상한 6건 중 2건은 근거 부족으로 먼저 차단됐습니다. 별도 독립 데이터셋이나 정확도 성능을 의미하지 않습니다. [평가 방법·실패 사례](docs/local-llm-new-query-evaluation-2026-12-06.md)

2026-12-15에는 기존 0~2행과 겹치지 않는 외부 한국어 독해 자료 5행을 추가 점검했습니다. 로컬 어댑터가 3건을 HOLD하고 2건은 30초 시간 제한에 걸렸습니다. 이는 업무 규정 평가나 독해 정확도가 아닙니다. [추가 결과와 한계](docs/klue-mrc-followup-2026-12-15.md)

검색 불용어를 추가하는 후보는 두 차단 사례를 개선했지만 단일 주제 질문에서 무관한 발췌까지 인정하는 반례가 있어 적용하지 않았습니다. [검색 후보 비교와 한계](docs/retrieval-comparison-2026-12-06.md)

섹션 단어 일치를 별도 비권한 진단으로 관찰하고, LLM 전송 전후 계획·원요청·근거를 재검증합니다. 새 질의 8건 중 통과 예상 3건은 현재 모두 차단돼 검색 개선은 남아 있습니다. [진단·검증 결과](docs/relevance-shadow-review-2026-12-06.md)

기본값은 `EGWA_LLM_MODE=disabled`입니다. 실제 키는 저장소·DB·감사 이벤트·API 응답에 저장하지 말고 배포 플랫폼의 Secret으로만 설정합니다.

```powershell
# 외부 OpenAI-compatible API 호출 모드 예시 (별도 과금 가능)
$env:EGWA_LLM_MODE="openai_compatible"
# EGWA_LLM_API_KEY는 PowerShell 사용자 환경변수 또는 배포 플랫폼 Secret으로 설정
$env:EGWA_LLM_MODEL="gpt-4.1-mini"
# 필요할 때만: 기본값 https://api.openai.com/v1
$env:EGWA_LLM_BASE_URL="https://api.openai.com/v1"
python -m uvicorn app.main:create_app --factory --reload
```

게이트 통과 run에서 `POST /api/runs/{run_id}/llm-proposal`을 호출합니다. 외부 API 모드에서는 **요청 문장과 선택된 공개 근거의 `id/title/excerpt`가 외부 제공자에게 전송됩니다.** 개인정보·기밀정보를 입력하지 마세요. 승인 사유·감사 로그·DB는 전송하지 않으며, API 키는 인증 헤더로만 제공자에 전달합니다. 로컬 전용 모드는 루프백 모델 서버로 요청과 근거를 전달합니다. `/health`의 `llm_mode`와 `llm_configured`로 활성화 상태를 확인할 수 있습니다.

실제 키로 smoke test를 하기 전에는 “LLM API 호출 검증 완료”라고 쓰지 않습니다. 구현의 오프라인 보장은 `tests/test_llm_proposal.py`의 가짜 provider로 확인합니다.

## 아키텍처

```text
업무 요청
  → Retriever (한국어 조사 제거 + 음절 bigram BM25)
  → EvidenceGate (점수·URL·발췌·유효기간·상충)
      ├─ 실패 → EVIDENCE_INSUFFICIENT (계획 없음)
      └─ 통과 → GatePass (frozen, gate만 발급)
                  → Planner (제한 JSON + canonical hash)
                  → 사람 승인 (plan hash 결속)
                  → MockExecutor (결정론, 부작용 없음)
                  → AuditLog (append-only + hash chain)
```

```text
DRAFT → RETRIEVING → EVIDENCE_INSUFFICIENT
                   ↘ PENDING_APPROVAL → APPROVED → EXECUTING → EXECUTED
                                      ↘ REJECTED             ↘ FAILED → RETRYING → EXECUTED / FAILED
```

```text
app/
  api/          FastAPI JSON routes + HTML pages
  domain/       상태 머신, GatePass, 레코드 모델
  services/     corpus, retrieval, evidence_gate, planner, execution, workflow, audit
  templates/    단일 흐름 데모 화면
  static/       vanilla JS/CSS (외부 CDN 없음)
data/public_corpus/
  documents.json, SOURCES.md
evals/
  cases.json, run_evals.py, results.json, results.md
tests/
openspec/changes/build-evidence-gated-work-agent/
Dockerfile, docker-compose.yml, render.yaml
```

## API와 오류 계약

| 메서드 | 경로 | 설명 |
|---|---|---|
| `POST` | `/api/runs` | 요청 생성 + 검색 + 게이트 + 계획 |
| `GET` | `/api/runs/{run_id}` | run 전체 상태·근거·계획·승인·실행·감사 |
| `POST` | `/api/runs/{run_id}/approval` | `approve` 또는 `reject` |
| `POST` | `/api/runs/{run_id}/executions` | idempotency key로 mock 실행 |
| `GET` | `/health` | DB·코퍼스·설정 hash·버전 |

주요 오류 코드: `E_STATE_CONFLICT`(409), `E_PLAN_HASH_MISMATCH`(409), `E_EVIDENCE_STALE`(409), `E_CONFIG_CHANGED`(409), `E_CORPUS_CHANGED`(409), `E_ALREADY_EXECUTED`(409), `E_RETRY_LIMIT`(409), `E_IN_PROGRESS`(409), `E_VALIDATION`(422), `E_SENSITIVE_INPUT`(422), `E_BODY_TOO_LARGE`(413), `E_RATE_LIMITED`(429), `E_NOT_FOUND`(404).

`approved_by`, `status`, `plan_hash`, `attempt` 등 서버 소유 필드는 요청 모델에서 `extra="forbid"`로 거부한다.

## 데이터와 한계

- **공개 문서 10건**은 국가법령정보센터 조달청 행정규칙의 제목·URL과 **검토용 요약 발췌**다. 원문을 복제하지 않았고 법적 효력을 주장하지 않는다. 이용 근거는 저작권법 제7조 제2호이며 상세는 [`data/public_corpus/SOURCES.md`](data/public_corpus/SOURCES.md).
- **합성 fixture 4건**은 상충·유효기간 만료·URL 누락을 검증하기 위한 자료이며 실제 조달 기준이 아니다. UI에서 `합성 fixture` 배지로 구분한다.
- **상충 탐지**는 `policy_key`가 태그된 문서에 한정된다. 점수 0.30 이상으로 드러난 정책 키에 대해 코퍼스 전체를 스캔하지만, 일반 문서의 의미적 모순을 탐지하지 않는다.
- **URL 검증**은 구조·도메인 allowlist 검사이며 원문 페이지를 실시간으로 가져오지 않는다. 원문 최신성은 보증하지 않는다.
- **검색 품질**은 LLM/RAG 성능이 아니라 재현 가능한 회귀 계약이다. 코퍼스가 작아 일반 조달 질의 성능으로 일반화할 수 없다.
- **SQLite**는 로컬 데모 저장소다. Render Free에서는 재배포·재시작·유휴 종료 시 **소실될 수 있으며(ephemeral)**, 자동 배포를 꺼도 보존되지 않는다. [알려진 실행 1건 내보내기와 복구 한계](docs/external-retrieval-and-retention-2026-12-15.md)를 참고한다. 감사 로그의 hash chain은 **변조 탐지 보조**이지 서버 관리자에 대한 tamper-proof 보장이 아니다.
- **인증 없음**. `run_id`는 128-bit UUID이고 IP당 rate limit이 있지만, 공개 데모의 승인은 실제 신원 인증이 아니다.

## Docker / Render

```powershell
docker compose up --build -d
# http://127.0.0.1:8000/health
# 8000 포트 충돌 시: $env:EGWA_PORT="8010"; docker compose up -d
```

- **검증 완료:** Docker 29.9.3에서 빌드·기동, `Up (healthy)`, non-root `uid=10001(appuser)`, `/health` 200(schema 1, WAL, 14문서), `/docs/verification` 200, 충분/부족/상충/승인 전 409/멱등 replay API 흐름 통과. 상세는 [`docs/verification.md`](docs/verification.md).
- 컨테이너는 non-root UID, `HEALTHCHECK`, `--factory` 실행을 사용한다.
- Compose에는 **영속 volume을 두지 않았다**. 데모 이력이 영속 운영 DB라고 오해되지 않게 하기 위함이다.
- Render Free 배포는 `render.yaml`을 참고한다. `EGWA_DB_PATH=/tmp/evidence_gated.db`이며 데이터는 재배포·재시작 시 소실될 수 있다.

## 문서

- [전문가 A/B/C 인터뷰·교차 검증 원장](docs/interview-decisions.md)
- [아키텍처와 정책 불변조건](docs/architecture.md)
- [소스 맵과 라이선스 확인](docs/source-map.md)
- [한국어 검색 설계와 ablation](docs/retrieval.md)
- [검증 기록 (pytest·평가·Docker)](docs/verification.md)
- [고정 평가 결과](evals/results.md)
- [OpenSpec change](openspec/changes/build-evidence-gated-work-agent/proposal.md)

## 채용 역량 → 구현 증거

| 역량 | 증거 |
|---|---|
| Agent 정책 설계 | `GatePass` 없이는 planner 호출 불가, 상태 전이표 단일화 |
| LLM 안전 통합 | 선택형 `LLM Proposal`은 근거 통과 뒤에만 호출, 서버 citation 검증·`HOLD`, plan/approval/execution 권한 없음 |
| 백엔드 안전성 | 승인 전 실행 409, plan hash 검증, CAS 전이, `BEGIN IMMEDIATE` |
| RAG 근거 통제 | 절대 점수 게이트, URL/발췌/유효기간/상충 검사, 합성 fixture 분리 |
| 데이터 모델링 | runs/evidence/plans/approvals/executions/audit_events + unique 제약 |
| 관측성 | seq 연속 감사, hash chain, 거부 요청 감사, `/health` |
| 오류 처리 | 멱등 재실행, 자동 1회 재시도, terminal 실패, stale run reconcile |
| 제품/UX | 2분 단일 흐름, 차단 사유·409 JSON 노출, 접근성 라벨·CSP |
| 검증 문화 | 2026-12-07 로컬 작업본 269 tests, 14 고정 평가; 실행 환경과 검증 범위는 상단 참고 |

## 라이선스

새 코드는 MIT License다. 기준 저장소 두 개에는 검토 시점 `LICENSE` 파일이 없었으므로 **소스 코드를 복사하지 않았고**, 구조·테스트 아이디어·공개 메타데이터만 참고했다. 자세한 내용은 [`docs/source-map.md`](docs/source-map.md)를 따른다.
