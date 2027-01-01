"""Screenshot every major screen of a running, prepared app (read-only). Usage: python e2e/screens.py [url]"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from seed import PASSWORD  # noqa: E402  (reads demo.env)

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
SHOTS = Path(__file__).parent / "screenshots"


def main():
    SHOTS.mkdir(exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        shot = lambda n: (page.wait_for_load_state("networkidle"), page.screenshot(path=SHOTS / f"ui-{n}.png", full_page=True))
        page.goto(BASE)
        shot("1-login")
        page.get_by_test_id("login-email").fill("demo@scriptmark.test")
        page.get_by_test_id("login-password").fill(PASSWORD)
        page.get_by_test_id("login-submit").click()
        page.get_by_test_id("new-exam").wait_for()
        shot("2-exams")
        page.get_by_test_id("new-exam").click()
        shot("3-new-exam")
        page.keyboard.press("Escape")
        page.get_by_role("link", name="Computing Fundamentals Exam (demo)").click()
        page.get_by_test_id("submission-table").wait_for()
        shot("4-dashboard")
        page.get_by_test_id("upload-papers").click()
        page.get_by_test_id("file-input").set_input_files(
            [str(Path(__file__).parents[1] / "samples" / "demo" / "D-blurred-page2.pdf")])
        shot("5-upload")
        page.get_by_test_id("upload-close").click()
        page.get_by_test_id("question-setup").click()
        page.get_by_test_id("question-prompt").wait_for()
        shot("6-setup")
        page.get_by_role("link", name="Exam Dashboard").click()
        page.get_by_role("link", name="Open review for B-partial").click()
        page.get_by_test_id("transcription").wait_for()
        shot("7-review")
        page.get_by_role("button", name="Next page").click()
        shot("8-review-page2")
        page.get_by_role("link", name="Map questions").first.click()
        shot("9-mapping")
        page.go_back()
        page.set_viewport_size({"width": 390, "height": 800})
        shot("10-review-narrow")
        browser.close()
    print("console errors:", errors)


if __name__ == "__main__":
    main()
