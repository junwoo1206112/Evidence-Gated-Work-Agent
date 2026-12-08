"""Optional Playwright smoke test.

This is intentionally excluded from the offline pytest default. It requires:
    pip install playwright
    playwright install chromium
    python -m uvicorn app.main:create_app --factory
    python scripts/e2e_browser.py

The in-process HTTP E2E is covered by tests/test_api_flows.py.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_URL = os.environ.get("EGWA_BASE_URL", "http://127.0.0.1:8000")
ARTIFACTS = Path(__file__).resolve().parents[1] / "artifacts"


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright가 설치되지 않았습니다: pip install playwright", file=sys.stderr)
        return 2

    ARTIFACTS.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            print(f"브라우저 실행 실패: {exc}\nplaywright install chromium", file=sys.stderr)
            return 2

        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(BASE_URL, wait_until="networkidle")
        page.get_by_role("button", name="① 충분 근거").click()
        page.get_by_text("승인 대기").first.wait_for(timeout=15000)

        page.get_by_role("button", name="승인 전 실행 시도 (409 확인)").click()
        page.get_by_text("E_STATE_CONFLICT").first.wait_for(timeout=10000)
        page.screenshot(path=str(ARTIFACTS / "01-before-approval-409.png"), full_page=True)
        page.locator("section.card").filter(
            has=page.get_by_role("heading", name="사람 승인")
        ).first.screenshot(path=str(ARTIFACTS / "01-approval-409.png"))

        # Automated fixture labels exercise the UI; they do not constitute a
        # human review or establish that a document is conflict-free.
        scope = page.locator("section.card").filter(has=page.get_by_role("heading", name="상충 검사 범위")).first
        entries = scope.locator("details")
        total = entries.count()
        assert total > 1
        progress = scope.locator('[aria-live="polite"]')
        assert f"판단과 사유 입력 0/{total}건" in progress.inner_text()
        first = entries.first
        first.locator("summary").click()
        first.locator("select").select_option("clear")
        first.locator("textarea").fill("자동 UI 테스트용 가상 검토")
        assert "저장되지 않은 입력 포함" in progress.inner_text()
        assert page.get_by_role("button", name="승인", exact=True).is_disabled()
        scope.get_by_role("button", name="검토 내용 저장 (부분 저장 가능)").click()
        page.get_by_text("상충 검토를 저장했습니다.").first.wait_for(timeout=10000)
        page.reload(wait_until="networkidle")
        scope = page.locator("section.card").filter(has=page.get_by_role("heading", name="상충 검사 범위")).first
        entries = scope.locator("details")
        assert f"판단과 사유 입력 1/{total}건" in scope.locator('[aria-live="polite"]').inner_text()
        assert page.get_by_role("button", name="승인", exact=True).is_disabled()
        entries.first.locator("summary").click()
        assert entries.first.locator("select").input_value() == "clear"
        assert entries.first.locator("textarea").input_value() == "자동 UI 테스트용 가상 검토"
        # A second tab changes a saved review; refresh must show server data.
        other = browser.new_page(viewport={"width": 1280, "height": 900})
        other.goto(page.url, wait_until="networkidle")
        other_scope = other.locator("section.card").filter(has=other.get_by_role("heading", name="상충 검사 범위")).first
        other_first = other_scope.locator("details").first
        other_first.locator("summary").click()
        other_first.locator("textarea").fill("다른 탭의 가상 검토")
        other_scope.get_by_role("button", name="검토 내용 저장 (부분 저장 가능)").click()
        other.get_by_text("상충 검토를 저장했습니다.").first.wait_for(timeout=10000)
        page.get_by_role("button", name="서버 상태 새로고침").click()
        entries = scope.locator("details")
        entries.first.locator("summary").click()
        assert entries.first.locator("textarea").input_value() == "다른 탭의 가상 검토"
        other.close()
        for index in range(entries.count()):
            entry = entries.nth(index)
            if entry.get_attribute("open") is None:
                entry.locator("summary").click()
            entry.locator("select").select_option("clear")
            entry.locator("textarea").fill("자동 UI 테스트용 가상 검토")
        scope.get_by_role("button", name="검토 내용 저장 (부분 저장 가능)").click()
        scope.get_by_text("사람 검토 완료").wait_for(timeout=10000)
        page.get_by_role("button", name="승인", exact=True).click()
        page.get_by_text("승인됨").first.wait_for(timeout=10000)

        page.get_by_role("button", name="모의 실행", exact=True).click()
        page.get_by_text("모의 실행 완료").first.wait_for(timeout=15000)
        page.screenshot(path=str(ARTIFACTS / "02-executed.png"), full_page=True)

        page.get_by_role("button", name="같은 키로 재요청 (멱등 확인)").click()
        page.get_by_text("같은 idempotency key 재요청").first.wait_for(timeout=10000)
        page.screenshot(path=str(ARTIFACTS / "03-idempotent-replay.png"), full_page=True)
        page.locator("section.card").filter(
            has=page.get_by_role("heading", name="모의 실행")
        ).first.screenshot(path=str(ARTIFACTS / "03-execution.png"))

        browser.close()
    print("browser e2e passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
