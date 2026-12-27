# runtime-surface-consistency 설계 결정

> 작성일: 2026-12-28
> 방법: 후보 3건에 대해 전문가 A/B/C 교차 반박 인터뷰 후 구현 범위를 확정했다.

## 1. 전문가 교차 검증 기록

### 전문가 A — 아키텍처·배포

- `Path(__file__).parents[2]`(evaluation_report, pages)와 `parents[1]`(config.from_env)는 설치 위치에 묶인 암묵 계약이다. Docker는 `COPY app ./app` + `pip install .`로 패키지를 두 벌 싣고, WORKDIR /app 이하의 COPY본이 site-packages를 가려 `parents[2]`가 우연히 /app이 된다.
- 단일 해석 함수 `repo_root()`를 둔다. 우선순위: `EGWA_REPO_ROOT` 환경변수 → 소스 체크아웃 폴백(`app` 모듈 상위). 이미지는 app을 site-packages에만 설치하고 소스 복사본을 지운다.

### 전문가 B — 신뢰성

- 폴백은 현재 배포를 그대로 유지해야 한다. 로컬 소스 실행: `parents[1]` = 저장소 루트 (현행과 동일). Render: uvicorn이 cwd의 `app` 패키지를 우선 해석하므로 `parents[1]` = 체크아웃 루트 (현행과 동일). 그래도 cwd 해석에 의존하지 않도록 `render.yaml`의 startCommand에 `EGWA_REPO_ROOT="$PWD"`를 명시한다.
- 검토 필터는 축소 방향만 허용한다. `save_conflict_review`는 현재 {EXECUTING, RETRYING, EXECUTED, REJECTED}만 막아 EVIDENCE_INSUFFICIENT·FAILED·APPROVED에서 검토를 허용하고, `save_question_review`는 상태 검사가 아예 없다. 두 API 모두 PENDING_APPROVAL에서만 허용하고 차단 상태군별 409를 테스트로 고정한다.
- 추가 발견: `.dockerignore`가 `evals/results.json`·`results.md`를 제외해 Docker 이미지의 `/evaluation`이 results_missing으로 퇴화한다. Render(전체 체크아웃)과 표면이 불일치한다. 체크인된 회귀 아티팩트를 이미지에 포함해 통일한다.
- Dockerfile 변경은 데몬 가동 후 빌드·기동·엔드포인트 재검증으로 확인한다. 데몬을 띄울 수 없으면 verification.md에 사실대로 미검증 상태로 기록한다.

### 전문가 C — 품질·프로세스·진실

- 스테일 브랜치 5종은 GitHub PR API로 전부 `merged=True`(PR #1~#5)를 확인했다. 로컬 `-D` 삭제와 원격 `push --delete`를 수행한다.
- webm(1.68MB)의 Release 이동은 gh CLI가 없어 이 환경에서 실행할 수 없다. 파일을 그대로 두고 안내 문구만 남긴다. git 히스토리 재작성은 감사 이력 보존과 force-push 위험 때문에 수행하지 않는다.
- README의 compose/Render 안내에 `EGWA_REPO_ROOT`를 문서화한다.

### 교차 검증 합의

repo_root 단일 해석 + 세 사용처 교체 + Dockerfile 단일 설치 + .dockerignore 결과 포함 + render.yaml 명시 경로. 검토 API PENDING_APPROVAL 게이트 + 차단 테스트. 브랜치 5종 삭제(API 검증). webm 이동 보류·안내.

## 2. 기술 결정

1. **`app/paths.py`**: `repo_root()` 함수 하나. `EGWA_REPO_ROOT`가 설정되면 절대경로로 사용하고, 아니면 `Path(__file__).resolve().parents[1]`(소스 체크아웃 루트)를 반환한다. 모듈 임포트 시점이 아니라 호출 시점에 환경변수를 읽어 테스트 주입과 프로세스 내 일관성을 함께 지원한다.
2. **사용처**: `config.from_env`(db·corpus 기본 경로), `pages.py`(docs/verification.md), `evaluation_report.py`(evals/results.json 등). 세 곳 모두 `repo_root()`로 교체한다.
3. **Dockerfile**: 소스를 `/tmp/src`로 임시 복사해 `pip install` 후 즉시 삭제한다. app 패키지는 site-packages에만 존재한다. `ENV EGWA_REPO_ROOT=/app`, data/docs/evals를 /app에 복사한다. non-root 사용자·HEALTHCHECK 계약은 유지한다.
4. **.dockerignore**: `evals/results.json`·`evals/results.md` 제외 줄을 삭제해 이미지가 회귀 결과를 포함한다.
5. **검토 게이트**: 두 저장 API 시작 시 `run.status != "PENDING_APPROVAL"`이면 409 `E_STATE_CONFLICT`("승인 대기 상태에서만 검토를 기록할 수 있습니다.")로 거절한다. 오류 코드·메시지를 두 API가 공유해 규칙이 한 문장으로 읽히게 한다.
6. **render.yaml**: `startCommand: EGWA_REPO_ROOT="$PWD" uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT`.

## 3. 거부한 대안

- **히스토리 재작성으로 webm 완전 제거**: force-push가 감사 이력(커밋 해시, README의 해시 인용)을 무효화한다. 트리 정리만으로도 신규 worktree는 가벼워지므로 재작성은 과잉이다. → 이번 변경에서 webm은 그대로 둔다.
- **repo_root를 Settings 필드로 승격**: 세 사용처 중 두 곳(pages, evaluation_report)이 Settings 없이 동작한다. 함수 수준 오버라이드가 표면을 가장 적게 늘린다.
- **검토 차단에 감사 이벤트 추가**: decide·execute의 차단 감사 계약과 무관하게 검토 저장은 부차 기록이다. 409 거절 자체가 클라이언트에 전달되므로 이번 범위에서는 감사를 늘리지 않는다.

## 4. 남은 수동 작업 안내 (webm Release 이동)

`docs/media/local-model-evidence-walkthrough-20261215.webm`(1.68MB)은 그대로 추적 상태로 둔다. gh CLI가 있는 환경에서 다음으로 옮긴 뒤 트리에서 제거한다(히스토리 재작성은 하지 않는다):

```powershell
gh release create evidence-walkthrough-20261215 --title "로컬 모델 증거 워크스루" --notes "docs/media에서 이관한 데모 영상"
gh release upload evidence-walkthrough-20261215 docs/media/local-model-evidence-walkthrough-20261215.webm
git rm docs/media/local-model-evidence-walkthrough-20261215.webm
```

