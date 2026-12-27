## 요구사항

- 외부 LLM provider는 HTTP redirect를 따르지 않는다. redirect 응답은 UNAVAILABLE(provider_unavailable)로 실패 폐쇄 종결한다 (MUST NOT follow).
- redirect가 발생해도 Authorization 헤더가 다른 origin으로 전달되지 않는다 (MUST NOT).
- provider는 환경 프록시(HTTP_PROXY 등)를 사용하지 않고 설정된 endpoint에 직접 연결한다 (MUST).
- 응답 크기 상한과 로컬 모드의 loopback 제한 계약은 그대로 유지한다 (MUST).
