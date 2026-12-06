# 선택형 LLM 제안 모드 — 인수인계 및 검증 기록

## 목적과 경계

LLM API 경험을 포트폴리오에 추가하되, 기존 Evidence-Gated Work Agent의 결정론적 권한 경계를 약화하지 않는다. LLM은 **제안 생성기**이며 계획·승인·실행 권한을 갖지 않는다.

```text
요청 → 결정론 검색 → EvidenceGate
                       ├─ 실패: 기존 EVIDENCE_INSUFFICIENT, LLM 호출 없음
                       └─ 통과: POST /llm-proposal
                                  → 요청 문장과 선택한 공개 근거 전송
                                  → JSON 구조/근거 ID/전체 발췌 일치 확인
                                  → ACCEPTED | HOLD | UNAVAILABLE
                                  → 감사 이벤트

기존 Planner → 사람 승인 → MockExecutor 경로는 독립적으로 유지
```

## 전문가 A/B/C 교차 검증 결론

| 관점 | 핵심 판단 | 구현 반영 |
|---|---|---|
| A — 아키텍처 | LLM 출력을 `plans`에 섞으면 deterministic hash와 오프라인 재현성이 약화된다. | 별도 `llm_proposals` 테이블, 기존 계획 hash 불변. |
| B — 보안 | 키·감사·승인 사유를 외부에 보내거나 provider 오류에서 fail-open하면 안 된다. | 환경변수 Secret만 사용, 최소 전송, 오류는 `HOLD`/`UNAVAILABLE`, 원문 prompt/응답은 감사에 저장하지 않음. |
| C — 포트폴리오 | 넓은 새 RAG보다 “제안 → 검증 → 보류”의 작은 수직 흐름이 채용 증거로 강하다. | 화면/API에서 `LLM 제안 (비권한)`으로 표시, 가짜 provider 평가 4개 추가. |

## 파일 책임

- `app/services/llm_proposal.py`: provider 인터페이스, OpenAI-compatible stdlib client, JSON/근거 검증.
- `app/services/workflow.py`: 게이트 통과·승인 대기 상태에서만 proposal을 요청하고, hash와 최소 메타데이터만 감사.
- `app/db.py`: `llm_proposals` 분리 저장. 계획/승인/실행 테이블은 변경하지 않음.
- `tests/test_llm_proposal.py`: 권한 경계, 게이트 실패 비호출, unknown citation HOLD, 기본 OFF 회귀, OpenAI-compatible 요청 최소화 단위 테스트.

## 수용 기준

1. 기본 모드에서 외부 네트워크 호출 없이 기존 흐름과 전체 테스트가 통과한다. 테스트 일부는 loopback 모의 서버를 사용한다.
2. 게이트 실패 run은 provider를 호출하지 않는다.
3. ACCEPTED proposal 뒤에도 run은 `PENDING_APPROVAL`, 승인/실행 기록은 0이다.
4. 존재하지 않는 근거 ID·형식 오류·provider 오류는 `HOLD` 또는 `UNAVAILABLE`이며 승인·실행을 열지 않는다.
5. 감사에는 provider/model/결정/hash만 남으며 API 키, 전체 prompt, 전체 raw response는 남지 않는다.

## 실제 API smoke test (사람이 키를 보유한 경우만)

1. 배포 플랫폼 Secret 또는 로컬 환경변수에 `EGWA_LLM_API_KEY`를 설정한다. 키를 채팅·README·Git에 붙여넣지 않는다.
2. `EGWA_LLM_MODE=openai_compatible`로 서버를 시작하고 `/health`의 `llm_configured: true`를 확인한다.
3. 충분 근거 preset으로 run을 만든 뒤 `LLM 인용 제안 요청`을 누른다.
4. `ACCEPTED` 또는 안전한 `HOLD`를 캡처한다. 이어서 승인 전 실행이 여전히 409인지 확인한다.
5. 실제 provider/model/날짜/결과만 별도 검증 기록에 작성한다. 실패면 실패로 남기고 성공으로 표현하지 않는다.

## 현재 사실

- 구현 및 가짜 provider 기반 오프라인 회귀 테스트는 완료됐다.
- 2026-12-06 Windows / Python 3.12.10 로컬 미커밋 작업본 전체 테스트 213 passed, 경고 1개. 자동 테스트는 실제 LLM 추론을 포함하지 않는다.
- 이 환경에는 실제 API Secret이 제공되지 않아, 실제 외부 API 호출 성공은 검증하지 않았다.
- 인용문 일치는 원문 전체의 문맥과 사실성을 보증하지 않으며 사람 검토가 필요하다. 사용자 요청 문장도 외부 제공자에게 전송된다.
- SQLite 선점으로 동일 run 중복 호출을 막으며 UNAVAILABLE은 같은 run에서 재시도할 수 있다. 강제 종료로 남은 선점은 자동 만료하지 않는다.

## 비용 없는 로컬 HTTP 통합 검증 (2026-12-05)

`tests/test_llm_local_http.py`는 `127.0.0.1`의 임시 **모의 서버**로 OpenAI 호환 HTTP 요청을 받고 정상 인용·위조 문구·서버 오류를 반환한다. 근거 부족 시 서버 미호출과 승인 전 실행 차단도 확인한다. 로컬 모델 추론, 모델 품질, 실제 OpenAI API 호출을 검증한 것은 아니다.

2026-12-05 이 PC의 `D:\Local-AI\Ollama`에 Ollama와 `qwen2.5:3b`를 설치했다. 초기 실제 호출은 109.8초, `HOLD / invalid_caveats`였다. 프롬프트의 필수 키·타입을 명시하고 표시하지 않는 caveats 문자열만 제한적으로 배열로 정규화한 후, 고정된 근거 충분 사례 2건을 각각 2회 실행해 총 4회 `ACCEPTED`였다. 마지막 실행은 4.59초와 6.89초였으며 이미 모델이 로드된 상태였다. 각 사례에서 승인 전 실행은 409였고, 별도 근거 부족 사례는 provider 호출 0회로 409였다. 이는 2개 고정 입력에 대한 smoke test로 일반 성능·사실성을 의미하지 않는다. 외부 유료 API는 호출하지 않았다.

재현: `python scripts/local_model_smoke.py --model qwen2.5:3b --timeout 120`. 결과는 표준 출력에 메타데이터만 남기며 임시 DB를 사용한다. 모델 서버가 실제로 로컬 추론하는지 별도로 확인한다.

이후 다른 고정 질의 10건을 같은 문서 집합에서 평가한 결과와 실패 사례는 [새 질의 평가](local-llm-new-query-evaluation-2026-12-06.md)를 참고한다.

로컬 서버와 모델을 별도로 준비한 후에만 아래처럼 설정한다. 루프백 서버가 모델 추론에 외부 서비스를 사용하는지는 별도 확인이 필요하다.

```powershell
$env:EGWA_LLM_MODE = "local_openai_compatible"
$env:EGWA_LLM_BASE_URL = "http://127.0.0.1:11434/v1"
$env:EGWA_LLM_MODEL = "<설치된 로컬 모델 이름>"
$env:EGWA_LLM_TIMEOUT_SECONDS = "120"
```

강제 종료 뒤 선점이 남으면 자동 재호출하지 않는다. 동일 DB를 사용하는 모든 서버·워커가 종료됐고 이전 호출의 결과를 확인할 수 없음을 확인한 뒤, 해당 run의 `llm_proposal_inflight` 행만 백업과 함께 수동 검토·삭제해야 한다. 실행 중 삭제하면 중복 호출될 수 있다.
