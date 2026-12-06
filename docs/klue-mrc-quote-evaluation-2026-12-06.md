# 외부 작성 한국어 독해 자료 인용 실험

KLUE-MRC 검증 자료의 앞 3개 항목을 순서대로 받아 `qwen2.5:3b` 로컬 어댑터에 질문과 지문을 전달했다. KLUE는 프로젝트 밖에서 구축된 공개 한국어 벤치마크이고, MRC 자료는 CC BY-SA 4.0으로 표시된다. 자료 원문은 결과 파일에 저장하지 않는다. 출처: https://huggingface.co/datasets/klue/klue 및 https://datasets-benchmarks-proceedings.neurips.cc/paper_files/paper/2021/file/98dce83da57b0395e163467c9dae521b-Paper-round2.pdf.

세 사례 모두 `HOLD / claim_not_supported_by_excerpt`였다. 시간은 각각 15.22초, 2.17초, 3.00초였다. 하나는 데이터셋에서 답변 불가능으로 표기된 질문이다. 모델 digest, 데이터 응답 해시와 각 ID는 `evals/klue_mrc_quote_20261206.json`에 기록했다.

현재 어댑터의 검증기는 답변 구절이 아니라 지문 전체와 주장 문장의 정확한 일치를 요구한다. 모델이 정상적인 부분 답변을 내더라도 HOLD될 수 있다. 따라서 이번 결과는 KLUE 독해 점수나 답변의 사실성 판정이 아니며, 3개 항목으로 모델 일반 성능을 추정할 수 없다. 기존 모델의 학습에 데이터가 포함됐는지도 확인하지 못했다. 공개 뉴스 자료를 다운로드해 로컬 모델에만 보냈고 외부 LLM API, 앱 게이트, 승인·실행은 사용하지 않았다.

## 교차 검토와 다음 단계

- 설계: 전체 발췌 일치와 질문의 답변 가능성·모델 독해 능력은 다른 지표다.
- 안전: 지문 일부가 잘려 숫자·부정이 왜곡되는 위험 때문에 기준을 임의 완화하지 않았다.
- 평가: KLUE-MRC는 업무 규정의 충돌 및 질문 포괄 평가가 아니다. 독립 자료의 소규모 적합성 점검으로만 남기고 별도 독립 주석의 업무 평가 세트를 확보해야 한다.

재현: `python scripts/evaluate_klue_mrc_quote.py <새 결과 파일>`. 네트워크에서 고정 세 행을 다시 받아 해시를 기록하므로 원본 데이터가 바뀌면 결과가 달라질 수 있다.

2026-12-06 로컬 미커밋 전체 회귀 `python -m pytest`: 250 passed, 경고 1건(Starlette TestClient의 httpx 사용 중단 예정).
