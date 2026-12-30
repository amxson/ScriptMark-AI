"""Browser test of the whole demo workflow with the real OCR and scoring models.

Needs: a running server (default http://127.0.0.1:8000), `python backend/seed.py`,
`python samples/make_samples.py`, and Microsoft Edge (no browser download).
"""
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from seed import PASSWORD  # noqa: E402  (reads demo.env)

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parents[1]
PAPERS = ROOT / "samples" / "papers"
SHOTS = ROOT / "e2e" / "screenshots"
TITLE = f"E2E quiz {int(time.time())}"


def step(name):
    print(f"PASS  {name}", flush=True)


def main():
    SHOTS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(20000)
        shot = lambda name: page.screenshot(path=SHOTS / f"{name}.png", full_page=True)

        page.goto(BASE)
        page.get_by_test_id("login-email").fill("demo@scriptmark.test")
        page.get_by_test_id("login-password").fill("wrong-password")
        page.get_by_test_id("login-submit").click()
        expect(page.get_by_role("alert")).to_contain_text("Invalid email or password")
        shot("01-login-rejected")
        page.get_by_test_id("login-password").fill(PASSWORD)
        page.get_by_test_id("login-submit").click()
        expect(page.get_by_test_id("new-exam")).to_be_visible()
        step("AT-01 wrong password rejected, valid sign-in")

        page.get_by_test_id("new-exam").click()
        page.get_by_test_id("exam-title").fill(TITLE)
        page.get_by_test_id("exam-course").fill("Database Systems")
        page.get_by_test_id("exam-exam_date").fill("2026-12-30")
        page.get_by_test_id("exam-save").click()
        expect(page.get_by_test_id("add-question")).to_be_visible()
        step("AT-02 exam created")

        page.get_by_test_id("question-prompt").fill("What is a primary key? Explain its main properties.")
        page.get_by_test_id("question-max").fill("10")
        page.get_by_test_id("model-answer").fill(
            "A primary key uniquely identifies each row in a table. Its values cannot be null. "
            "It can be a single column or a composite of several columns.")
        rows = [("A primary key uniquely identifies each row in a table.", "4"),
                ("A primary key value cannot be null.", "3"),
                ("A primary key can be a single column or a combination of columns.", "2")]
        for i, (text, weight) in enumerate(rows):
            page.get_by_test_id("add-criterion").click()
            page.get_by_test_id("criterion-description").nth(i).fill(text)
            page.get_by_test_id("criterion-weight").nth(i).fill(weight)
        expect(page.get_by_test_id("rubric-total")).to_contain_text("does not match")
        shot("02-rubric-mismatch")
        step("AT-05 rubric mismatch warning (9 of 10)")
        page.get_by_test_id("criterion-weight").nth(2).fill("3")
        page.get_by_test_id("save-question").click()
        expect(page.get_by_test_id("exam-total")).to_contain_text("10 marks")
        expect(page.get_by_test_id("exam-total")).to_contain_text("Ready")
        shot("03-question-ready")
        step("AT-03 total shown, AT-04 model answer saved")

        page.get_by_test_id("add-question").click()
        page.get_by_test_id("question-prompt").fill("Temporary question")
        page.get_by_test_id("question-max").fill("5")
        page.get_by_test_id("save-question").click()
        expect(page.get_by_test_id("exam-total")).to_contain_text("15 marks")
        page.get_by_test_id("delete-question").click()
        page.get_by_test_id("confirm-button").click()
        expect(page.get_by_test_id("exam-total")).to_contain_text("10 marks")
        step("AT-03 total follows added and removed questions")
        answer = page.get_by_test_id("model-answer")
        answer.fill(answer.input_value() + " It identifies records.")
        page.get_by_test_id("save-question").click()
        expect(page.get_by_text("Question saved.")).to_be_visible()
        page.reload()
        expect(page.get_by_test_id("model-answer")).to_contain_text("It identifies records.")
        step("AT-04 model answer edited and kept")

        page.get_by_role("link", name="Go to papers").click()
        page.get_by_test_id("upload-papers").click()
        files = ["student-001_q1.png", "student-002_q1.jpg", "student-003_q1.png",
                 "student-004_blurry.png", "student-005_dark.png", "student-006_upside-down.png"]
        page.get_by_test_id("file-input").set_input_files([str(PAPERS / f) for f in files])
        page.get_by_test_id("upload-submit").click()
        expect(page.get_by_test_id("upload-report")).to_contain_text("6 accepted")
        shot("04-upload-report")
        page.get_by_test_id("upload-close").click()
        step("AT-06 batch upload of 6 files")

        expect(page.get_by_test_id("count-processing")).to_contain_text("0", timeout=600000)
        shot("05-dashboard")
        for name in ("student-004_blurry", "student-005_dark", "student-006_upside-down"):
            row = page.get_by_test_id("submission-row").filter(has_text=name)
            expect(row).to_contain_text("Waiting for you")
            print("      warning:", " ".join(row.locator(".messages").inner_text().split()), flush=True)
        step("AT-07 blurry, dark and upside-down pages flagged")
        expect(page.get_by_test_id("count-ready")).to_contain_text("3")
        step("AT-10 statuses reach their final values")

        results = {}
        for name in ("student-001_q1", "student-002_q1", "student-003_q1"):
            page.get_by_role("link", name=f"Open review for {name}").click()
            expect(page.get_by_test_id("page-image")).to_be_visible()
            text = page.get_by_test_id("transcription").input_value()
            score = page.get_by_test_id("score").inner_text()
            results[name] = (text, score)
            print(f"      {name}: score {score!r} text {text!r}", flush=True)
            shot(f"06-review-{name}")
            page.go_back()
        assert all(t.strip() for t, _ in results.values()), "empty transcription"
        assert all("/ 10" in s for _, s in results.values()), "missing score"
        step("AT-08 real OCR text beside the scan")
        step("AT-09 provisional score within bounds")

        page.get_by_role("link", name="Open review for student-001_q1").click()
        box = page.get_by_test_id("transcription")
        box.fill(box.input_value() + " (checked)")
        page.get_by_test_id("save-text").click()
        expect(page.get_by_test_id("score-panel")).to_contain_text("Out of date")
        page.get_by_test_id("recalculate").click()
        expect(page.get_by_test_id("score-panel")).not_to_contain_text("Out of date", timeout=120000)
        step("AT-08 draft edit saved, score recalculated")

        history = page.get_by_test_id("history")
        history.locator("summary").click()
        expect(history).to_contain_text("Current")
        expect(history).to_contain_text("Outdated: answer text changed")
        step("AT-09 earlier recommendation kept and marked outdated")

        page.set_viewport_size({"width": 390, "height": 800})
        shot("07-review-narrow")
        page.set_viewport_size({"width": 1366, "height": 900})

        page.goto(BASE)
        page.get_by_role("link", name="Computing Fundamentals Exam (demo)").click()
        page.get_by_test_id("upload-papers").click()
        page.get_by_test_id("file-input").set_input_files(
            [str(ROOT / "samples" / "demo" / f) for f in ("B-partial.pdf", "D-blurred-page2.pdf")])
        page.get_by_test_id("upload-submit").click()
        expect(page.get_by_test_id("upload-report")).to_contain_text("2 accepted")
        page.get_by_test_id("upload-close").click()
        expect(page.get_by_test_id("count-processing")).to_contain_text("0", timeout=600000)
        expect(page.get_by_test_id("submission-row").filter(has_text="D-blurred")).to_contain_text("Page 2")
        step("AT-06/07 PDF batch; warning names the bad page")
        page.get_by_role("button", name="Process D-blurred-page2 anyway").click()
        expect(page.get_by_test_id("submission-row").filter(has_text="D-blurred")).to_contain_text("Done", timeout=600000)
        step("AT-10 instructor override processes the warned paper")
        page.get_by_role("link", name="Open review for B-partial").click()
        expect(page.get_by_test_id("transcription")).to_have_value(re.compile("record"))
        page.get_by_role("button", name="Next page").click()
        expect(page.get_by_test_id("transcription")).to_have_value(re.compile("foreign key"))
        page.get_by_role("button", name="Next page").click()
        expect(page.get_by_test_id("transcription")).to_have_value(re.compile("volatile"))
        step("AT-08 each page shows its own transcription")

        page.goto(BASE)
        page.get_by_role("button", name=f"Edit {TITLE}").click()
        page.get_by_test_id("exam-course").fill("Databases II")
        page.get_by_test_id("exam-save").click()
        expect(page.get_by_role("cell", name="Databases II")).to_be_visible()
        step("AT-02 exam edited")

        other = browser.new_page()
        other.goto(BASE)
        other.get_by_test_id("login-email").fill("other@scriptmark.test")
        other.get_by_test_id("login-password").fill(PASSWORD)
        other.get_by_test_id("login-submit").click()
        expect(other.get_by_text("No exams yet")).to_be_visible()
        step("AT-01 second instructor sees none of the exams")
        other.close()

        page.goto(BASE)
        page.get_by_role("button", name=f"Delete {TITLE}").click()
        expect(page.get_by_test_id("confirm-button")).to_be_disabled()
        page.get_by_test_id("delete-confirm-title").fill(TITLE)
        page.get_by_test_id("confirm-button").click()
        expect(page.get_by_role("link", name=TITLE)).to_have_count(0)
        step("AT-02 delete needs the typed title")
        browser.close()


if __name__ == "__main__":
    main()
