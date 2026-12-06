# 새 질의 평가 명세

## Requirements

### Requirement: 분리된 평가 결과
평가는 기존 smoke 질의와 다른 고정 질의를 사용해야 한다 (MUST). 동일 코퍼스를 공유하므로 독립 문서 또는 일반화 성능으로 표현하지 않는다 (MUST NOT).

#### Scenario: 근거 충분
- **WHEN** 게이트가 통과한 run에서 로컬 모델을 호출한다
- **THEN** 모델 결과 ACCEPTED/HOLD/UNAVAILABLE, 소요 시간, 호출 횟수와 승인 전 실행 409를 별도 기록한다

#### Scenario: 근거 부족 또는 상충
- **WHEN** 게이트가 run을 차단한다
- **THEN** 모델 provider 호출이 0인지 별도로 기록하며 모델 출력 분모에 포함하지 않는다

#### Scenario: 호출 환경
- **WHEN** 평가를 실행한다
- **THEN** 숫자형 loopback endpoint만 허용하고 임시 DB와 공용 텍스트를 사용하며 요청·원시 출력·비밀정보는 결과에 저장하지 않는다
