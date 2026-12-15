# 선택형 로컬 티켓 HTTP 증거 — 2026-12-15

## 범위

기존 공개 Agent의 계획은 `network_calls=false`, `external_side_effects=false`이며 기존 `WorkflowService.execute()`는 모의 실행과 자동 재시도를 수행한다. 이 경로를 티켓 POST로 바꾸지 않았다. 대신 `app.local_sandbox_demo`라는 별도 로컬 전용 앱을 만들고, 티켓 내용을 보여주는 별도 승인 해시 뒤에만 `app.sandbox_ticket_service`로 HTTP POST하도록 했다. 기본 Render 앱은 이 로컬 앱을 불러오지 않는다.

실제 로컬 모델 `qwen2.5:3b`의 인용 일치 제안 1건으로 [전체 흐름 실행 결과](../evals/local_ticket_proof_20261215.json)를 남겼다. `challenge_supported_04`를 사용했으며 모델 digest·사례·코퍼스 해시는 결과 파일에 있다. 문의와 티켓은 합성 데모 자료다.

## 관찰

| 검사 | 실제 결과 |
|---|---|
| 로컬 모델 호출 | HTTP 200, `ACCEPTED` 인용 일치, 8.98초 |
| 최초 티켓 실행 시도 | 409 차단 |
| 원래 Agent run 승인 후, 별도 티켓 승인 전 | 409 차단 |
| 별도 승인 후 HTTP POST | 샌드박스 티켓 1건 생성 |
| 샌드박스 GET | 같은 티켓 조회 성공 |
| 동일 멱등키 재호출 | 동일 티켓 ID 반환 |
| 원래 mock 실행 | 0건 |

이 결과는 한 합성 사례의 통합 시연이다. `ACCEPTED`는 인용 문자열 일치일 뿐 질문 전체 충족이나 정책의 사실성을 증명하지 않는다. 스크립트가 `--acknowledge-demo-review` 플래그 아래 검토 항목을 자동으로 `clear` 처리했으므로 **독립적인 사람 검토 성능 또는 실제 검토자 인증의 증거가 아니다.**

## 재현

```powershell
ollama list
python scripts/run_local_ticket_proof.py --model qwen2.5:3b --timeout 120 --acknowledge-demo-review
```

스크립트는 로컬의 임시 Agent DB와 무작위 loopback 포트의 별도 FastAPI 티켓 서버를 사용한다. 외부 URL·프록시·리다이렉트로 티켓 요청을 보내지 않는다. 두 앱을 수동으로 띄울 때는 다음과 같다.

```powershell
# 터미널 1: 합성 티켓 저장소
python -m uvicorn app.sandbox_ticket_service:create_app --factory --host 127.0.0.1 --port 9009
# 터미널 2: 명시적 선택형 로컬 Agent API; EGWA_CONFLICT_ANCHOR_KEY와 Ollama 설정 필요
python -m uvicorn app.local_sandbox_demo:create_app --factory --host 127.0.0.1 --port 8001
```

로컬 앱의 `/local-sandbox/{run_id}/prepare`, `/approve`, `/execute`는 별도 티켓 검토 API다. `prepare`의 정확한 payload와 해시를 검토한 뒤 `approve`에 해시를 제출한다. 기존 `/api/runs/{run_id}/executions`는 계속 모의 실행만 한다.

## 남은 제한

- 별도 티켓 승인과 샌드박스 티켓은 프로세스 메모리에만 있어 재시작 후 사라진다.
- 로컬 API에는 사용자 신원 인증이나 영속 감사가 없다. loopback 접근 제한은 실제 인증을 대체하지 않는다.
- 기존 run이 실제 고객 업무용으로 승인된 것은 아니다. 실서비스와 연결하려면 별도 정책·인증·영속성 설계가 필요하다.
- [35초 무음 자막 영상](media/local-model-evidence-walkthrough-20261215.webm)은 저장된 실제 모델 평가와 로컬 티켓 실행 결과를 설명한다. 실시간 추론 녹화는 아니다. 기존 GitHub Release 영상은 결정론적 게이트/모의 실행 시연이다.
