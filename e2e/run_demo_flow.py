"""Browser test of the whole demo workflow with the real OCR and scoring models.

Needs: a running server (default http://127.0.0.1:8000), `python backend/seed.py`,
`python samples/make_samples.py`, and Microsoft Edge (no browser download).
"""
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image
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


def count(page, key):
    return page.get_by_test_id(f"count-{key}").locator("strong")


def no_sideways_scroll(page, screen):
    wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert wide <= 0, f"{screen}: page is {wide}px wider than the window"


def extra_files():
    """A blank page, a text file and two good scans used only by this test."""
    folder = Path(tempfile.mkdtemp(prefix="scriptmark-e2e-"))
    Image.new("RGB", (1240, 1754), "white").save(folder / "blank-page.png")
    (folder / "grading_notes.txt").write_text("not an answer sheet")
    shutil.copy(PAPERS / "student-001_q1.png", folder / "copy-one.png")
    shutil.copy(PAPERS / "student-001_q1.png", folder / "copy-two.png")
    rescan = Image.open(PAPERS / "student-002_q1.jpg").convert("RGB")
    rescan.save(folder / "rescan.png")
    return folder


def main():
    SHOTS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(20000)
        errors = []
        # The signed-out check and the deliberately wrong password answer 401 by design.
        page.on("console", lambda m: m.type == "error" and "401" not in m.text and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        extra = extra_files()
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
        expect(page.get_by_test_id("rubric-total")).to_contain_text("Mismatch")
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

        page.get_by_role("link", name="Exam Dashboard").click()
        page.get_by_test_id("upload-papers").click()
        files = ["student-001_q1.png", "student-002_q1.jpg", "student-003_q1.png",
                 "student-004_blurry.png", "student-005_dark.png", "student-006_upside-down.png"]
        page.get_by_test_id("file-input").set_input_files([str(PAPERS / f) for f in files])
        page.get_by_test_id("upload-submit").click()
        expect(page.get_by_test_id("upload-report")).to_contain_text("6 accepted")
        shot("04-upload-report")
        page.get_by_test_id("upload-close").click()
        step("AT-06 batch upload of 6 files")

        expect(count(page, "processing")).to_have_text("0", timeout=600000)
        shot("05-dashboard")
        for name in ("student-004_blurry", "student-005_dark", "student-006_upside-down"):
            row = page.get_by_test_id("submission-row").filter(has_text=name)
            expect(row).to_contain_text("Waiting for you")
            print("      warning:", " ".join(row.locator(".messages").inner_text().split()), flush=True)
        step("AT-07 blurry, dark and upside-down pages flagged")
        expect(count(page, "ready")).to_have_text("3")
        step("AT-10 statuses reach their final values")

        page.get_by_test_id("filter-attention").click()
        expect(page.get_by_test_id("submission-row")).to_have_count(3)
        page.get_by_test_id("filter-ready").click()
        expect(page.get_by_test_id("submission-row")).to_have_count(3)
        page.get_by_test_id("filter-all").click()
        page.get_by_test_id("search").fill("dark")
        expect(page.get_by_test_id("submission-row")).to_have_count(1)
        page.get_by_test_id("search").fill("")
        step("AT-10 filter chips and search")

        page.get_by_test_id("upload-papers").click()
        page.get_by_test_id("file-input").set_input_files(
            [str(extra / f) for f in ("grading_notes.txt", "copy-one.png", "copy-two.png", "blank-page.png")])
        files_list = page.get_by_test_id("file-list")
        expect(files_list.locator("li").filter(has_text="grading_notes.txt")).to_contain_text("Excluded")
        expect(files_list.locator("li").filter(has_text="copy-two.png")).to_contain_text("Duplicate")
        expect(page.get_by_test_id("upload-summary")).to_contain_text("2 valid")
        shot("04b-upload-validation")
        page.get_by_test_id("upload-submit").click()
        # copy-one has the same bytes as student-001, so the server refuses it as a duplicate
        expect(page.get_by_test_id("upload-report")).to_contain_text("1 accepted, 1 duplicate, 0 failed")
        expect(files_list.locator("li").filter(has_text="copy-one.png")).to_contain_text("Duplicate")
        page.get_by_test_id("upload-close").click()
        expect(count(page, "processing")).to_have_text("0", timeout=600000)
        expect(count(page, "total")).to_have_text("7")
        expect(page.get_by_test_id("submission-row").filter(has_text="blank-page")).to_contain_text("No handwriting")
        step("AT-06/07 unsupported and duplicate files separated; blank page flagged")

        page.get_by_role("button", name="Replace scan of student-004_blurry").click()
        page.get_by_test_id("replace-input").set_input_files(str(extra / "rescan.png"))
        page.get_by_test_id("replace-submit").click()
        row = page.get_by_test_id("submission-row").filter(has_text="student-004_blurry")
        expect(row).to_contain_text("Ready for Review", timeout=600000)
        expect(row).to_contain_text("rescan.png")
        expect(count(page, "total")).to_have_text("7")
        step("AT-07 flagged scan replaced without a second submission")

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

        review_url = page.url
        exam_url = BASE + page.get_by_role("link", name="Exam Dashboard").get_attribute("href")
        for width, height in ((1366, 900), (900, 800), (390, 800)):
            page.set_viewport_size({"width": width, "height": height})
            for screen, url in (("exams", BASE), ("dashboard", exam_url), ("upload", exam_url + "?upload=1"),
                                ("questions", exam_url + "/questions"), ("review", review_url),
                                ("mapping", review_url.split("?")[0] + "/mapping")):
                page.goto(url)
                page.wait_for_load_state("networkidle")
                no_sideways_scroll(page, f"{screen} at {width}px")
                if width != 900:
                    shot(f"layout-{screen}-{width}")
        page.goto(exam_url)
        page.get_by_role("button", name="Menu").click()
        page.get_by_role("link", name="Question & Rubric Setup").click()
        expect(page.get_by_test_id("question-prompt")).to_be_visible()
        expect(page.get_by_role("button", name="Menu")).to_have_attribute("aria-expanded", "false")
        page.set_viewport_size({"width": 1366, "height": 900})
        step("Layouts fit at 1366, 900 and 390 px; narrow menu works")

        page.get_by_role("link", name="Side-by-Side Review").click()
        expect(page.get_by_test_id("page-image")).to_be_visible()
        page.get_by_role("link", name="Batch Upload").click()
        expect(page.get_by_test_id("file-input")).to_be_attached()
        page.get_by_role("button", name="Close dialog").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(page.get_by_role("link", name="Batch Upload")).to_be_focused()
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Side-by-Side Review")).to_be_focused()
        step("Sidebar links open review and upload; focus returns after closing a dialog")

        page.goto(BASE)
        page.get_by_role("link", name="Computing Fundamentals Exam (demo)").click()
        page.get_by_test_id("upload-papers").click()
        page.get_by_test_id("file-input").set_input_files(
            [str(ROOT / "samples" / "demo" / f) for f in ("B-partial.pdf", "D-blurred-page2.pdf")])
        page.get_by_test_id("upload-submit").click()
        expect(page.get_by_test_id("upload-report")).to_contain_text("2 accepted")
        page.get_by_test_id("upload-close").click()
        expect(count(page, "processing")).to_have_text("0", timeout=600000)
        expect(page.get_by_test_id("submission-row").filter(has_text="D-blurred")).to_contain_text("Page 2")
        step("AT-06/07 PDF batch; warning names the bad page")
        page.get_by_role("button", name="Process D-blurred-page2 anyway").click()
        expect(page.get_by_test_id("submission-row").filter(has_text="D-blurred")).to_contain_text("Ready for Review", timeout=600000)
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
        page.get_by_test_id("logout").click()
        expect(page.get_by_test_id("login-email")).to_be_visible()
        page.goto(BASE + "/exams/1")
        expect(page.get_by_test_id("login-email")).to_be_visible()
        step("AT-01 sign out ends the session")
        assert not errors, f"console errors: {errors}"
        step("No console errors")
        browser.close()


if __name__ == "__main__":
    main()
