# 영어 어형 후보 개발 진단 결과 (2026-12-28)

근거: [결과 전 사전등록](english-morphology-followup-preregistration-2026-12-28.md), [26문항 원시 결과](../evals/financebench_original_pdf_morphology_dev.json). 이 26문항은 과거 실패를 알고 선택한 **개발 자료**다. 별도 독립 질문·PDF는 사용하지 않았다.

| 경로 | top-1 | top-5 | top-10 | 모든 gold top-10 |
|---|---:|---:|---:|---:|
| 기존 기본값 | 2/26 | 2/26 | 3/26 | 3/26 |
| 기존 영어 어휘 옵트인 | 3/26 | 4/26 | 5/26 | 4/26 |
| 이번 어형 옵트인 | 2/26 | 5/26 | 6/26 | 5/26 |

기본값 기준 기존 적중 `financebench_id_00995`(rank 1)와 `financebench_id_00464`(rank 7)는 이번 후보에서도 top-10에 없다. 영어 어휘 후보 대비 `financebench_id_01198` 한 건이 새로 들어왔지만 **사전 등록 조건 ‘기존 적중 3건 모두 유지’에 실패**했다. 따라서 후보는 **기각**, 제품 기본값과 승인 게이트는 그대로 둔다. 별도 독립 자료 평가는 이 기각 후보의 승급을 위해 진행하지 않는다.

재현: `python scripts/evaluate_financebench_original_pdf.py --offline --english-lexical --english-morphology` (원본 PDF·질문 SHA 검사 후 실행). 기본값은 `Retriever(corpus)`이고 어형 처리는 `english_lexical=True, english_morphology=True`에서만 켜진다. 숫자·대문자 약어·Title Case 이름은 어형 접기에서 제외한다. 이 결과는 **근거 페이지 검색**만 측정하며 답변 정확도나 승인 성능이 아니다.
