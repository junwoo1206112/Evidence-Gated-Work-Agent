## 요구사항

- 컨테이너 이미지는 런타임이 실제로 읽는 파일만 포함한다: 코퍼스 문서, docs/verification.md, docs/retrieval-ablation.md, evals/results.json (MUST).
- 런타임이 읽지 않는 연구 로그, 평가 탐색 결과, 미디어 산출물을 이미지에 싣지 않는다 (MUST NOT).
- 빌드 후 /health·/docs/verification·/api/evaluation-report(ablation 표 포함)가 이미지에서 동작해야 한다 (MUST).
- 이미지 내용 변경은 로컬 소스 실행·Render 배포의 리소스 해석을 변경하지 않는다 (MUST).
