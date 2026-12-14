# 외부 작성 한국어 독해 자료 추가 점검

2026-12-15 KST에 기존 KLUE-MRC 0~2행과 겹치지 않는 validation 30~34행을 순서대로 고정해 로컬 `qwen2.5:3b` 제안 어댑터를 호출했다. 스크립트는 지문·질문 원문을 결과 파일에 복제하지 않고 데이터 응답 SHA-256, 모델 digest, 행 ID, 상태와 소요 시간만 남긴다. 출처와 라이선스: [KLUE 데이터셋](https://huggingface.co/datasets/klue/klue), CC BY-SA 4.0.

| 구분 | 결과 |
|---|---|
| 대상 | 외부 작성 검증 자료 5행; 답변 가능 3행, 불가능 2행 |
| 어댑터 상태 | `HOLD/claim_not_supported_by_excerpt` 3건, `UNAVAILABLE/provider_unavailable` 2건 |
| 시간 제한 | 30초 초과 2건(30, 31행). 나머지 소요 15.48초, 5.88초, 4.17초 |
| 기록 | [`evals/klue_mrc_quote_20261215_rows30_34.json`](../evals/klue_mrc_quote_20261215_rows30_34.json) |

**해석:** 이 어댑터는 전체 발췌와 주장 문장의 정확한 일치를 요구해 부분 답변을 보류할 수 있다. 이번 5행에서 `ACCEPTED`는 없었다. 답변 가능 3행의 보류·시간 초과를 정상적인 정답 처리로 셀 수 없다. 답변 불가능 2행의 보류·시간 초과도 정확한 거절 능력을 입증하지 않는다. 기존 0~2행을 개발자가 이미 봤고, 새 행도 실행 후 결과를 분석했으므로 향후 튜닝에 사용할 경우 블라인드 holdout이 아니다. KLUE-MRC는 업무 정책 검색·상충·승인 평가가 아니다.

재현: `python scripts/evaluate_klue_mrc_quote.py <새 결과 경로> --offset 30 --length 5`. 기존 결과 파일을 덮어쓰지 않는다. 범위·출력 계약은 `tests/test_klue_mrc_quote.py`가 검사한다. 이 결과만으로 게이트 임계값이나 승인 정책을 변경하지 않았다.
