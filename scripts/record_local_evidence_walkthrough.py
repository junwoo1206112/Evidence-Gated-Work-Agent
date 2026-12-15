"""Record a silent, captioned walkthrough of saved local-model evidence.

This video shows recorded JSON results. It is not a recording of live inference.
"""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CHALLENGE = ROOT / "evals/local_model_challenge_20261215_results.json"
TICKET = ROOT / "evals/local_ticket_proof_20261215.json"
OUTPUT = ROOT / "docs/media/local-model-evidence-walkthrough-20261215.webm"


def main() -> None:
    challenge = json.loads(CHALLENGE.read_text(encoding="utf-8"))
    ticket = json.loads(TICKET.read_text(encoding="utf-8"))
    cases = {item["id"]: item for item in challenge["cases"]}
    assert challenge["model"] == ticket["model"]
    assert challenge["model_digest"] == ticket["model_digest"]
    assert challenge["case_set_sha256"] == ticket["case_sha256"]
    assert challenge["case_count"] == 12 and challenge["model_calls"] == 3
    assert challenge["gate_expectation_matches"] == 11
    assert cases["challenge_supported_04"]["decision"] == "ACCEPTED"
    assert cases["challenge_supported_02"]["decision"] == "HOLD"
    assert cases["challenge_supported_01"]["actual_gate"] == "block"
    assert ticket["ticket_created"] and ticket["ticket_retrieved"] and ticket["replay_same_ticket"]

    slides = [
        ("실제 로컬 모델 평가", "Ollama qwen2.5:3b", "공개 Render 데모는 LLM OFF · 이 영상은 저장된 평가 결과를 설명합니다."),
        ("재현 명령", "python scripts/evaluate_local_challenge.py --model qwen2.5:3b --timeout 120", "새로 작성한 질문 12건 · 기존 14문서 코퍼스 · 모델 digest 357c53fb…"),
        ("관찰 결과", "게이트 예상 판정 11/12", "실제 모델 호출 3건: 인용 일치 1건 · HOLD 2건"),
        ("실패와 보류도 공개", "지원 예상 1건이 EVIDENCE_INSUFFICIENT로 차단", "통과한 2건은 claim_not_supported_by_excerpt로 HOLD"),
        ("격리된 도구 호출", "별도 승인 전 409 → 로컬 티켓 POST · GET 성공", "동일 키 재호출은 같은 티켓 · 기존 mock 실행 0건"),
        ("증거의 한계", "인용 일치 ≠ 답변 정확도", "합성 자료와 작성자 라벨 · 독립 사람 검토 아님 · 실제 고객 시스템 미연결"),
    ]
    style = """<style>body{margin:0;background:#101b2b;color:#f4f7ff;font-family:'Malgun Gothic',Arial,sans-serif}
    main{padding:80px 95px} .tag{color:#72c7ff;font-size:25px;font-weight:700}h1{font-size:64px;line-height:1.2;margin:48px 0 30px}
    .value{font-size:43px;color:#f7ce73;font-weight:700;line-height:1.4;word-break:break-word}.note{font-size:27px;line-height:1.5;margin-top:52px;color:#c9d9e8}
    footer{position:absolute;bottom:30px;left:95px;font-size:21px;color:#8fa3b8}</style>"""
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 720}, record_video_dir=str(OUTPUT.parent), record_video_size={"width": 1280, "height": 720})
        page = context.new_page()
        for number, (title, value, note) in enumerate(slides, 1):
            import html

            page.set_content(f"{style}<main><div class='tag'>LOCAL MODEL EVIDENCE · 2026-12-15</div><h1>{html.escape(title)}</h1><div class='value'>{html.escape(value)}</div><div class='note'>{html.escape(note)}</div></main><footer>{number} / {len(slides)} · 실제 결과 JSON 기반 · 무음 자막 영상</footer>")
            page.wait_for_timeout(5000)
        video = page.video
        page.close()
        raw_video = Path(video.path())
        video.save_as(str(OUTPUT))
        context.close()
        browser.close()
        if raw_video != OUTPUT:
            raw_video.unlink(missing_ok=True)
    print(OUTPUT)


if __name__ == "__main__":
    main()
