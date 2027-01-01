"""US-10 and recovery with the real models: queued, processing, quality warning, failed, retry,
ready, and a server restart in the middle of processing.

Starts its own server on a temporary data folder: python e2e/verify_status.py
"""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(tempfile.mkdtemp(prefix="scriptmark-status-"))
ENV = os.environ | {"SCRIPTMARK_DATA": str(DATA)}
PORT = 8797
BASE = f"http://127.0.0.1:{PORT}"
sys.path.insert(0, str(ROOT / "backend"))


def start_server():
    log = open(DATA / "server.log", "a")
    proc = subprocess.Popen([sys.executable, "serve.py", "--port", str(PORT)],
                            cwd=ROOT / "backend", env=ENV, stdout=log, stderr=log)
    for _ in range(90):
        try:
            urllib.request.urlopen(BASE, timeout=2)
            return proc
        except OSError:
            time.sleep(1)
    proc.kill()
    raise RuntimeError("server did not start")


def step(name):
    print(f"PASS  {name}", flush=True)


def main():
    os.environ["SCRIPTMARK_DATA"] = str(DATA)
    from seed import PASSWORD
    subprocess.run([sys.executable, "seed.py"], cwd=ROOT / "backend", env=ENV, check=True, capture_output=True)
    server = start_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 1366, "height": 900})
            page.set_default_timeout(30000)
            page.goto(BASE)
            page.get_by_test_id("login-email").fill("demo@scriptmark.test")
            page.get_by_test_id("login-password").fill(PASSWORD)
            page.get_by_test_id("login-submit").click()
            page.get_by_role("link", name="Computing Fundamentals Exam (demo)").click()
            exam_url = page.url
            row = lambda name: page.get_by_test_id("submission-row").filter(has_text=name)

            page.get_by_test_id("upload-papers").click()
            page.get_by_test_id("file-input").set_input_files(
                [str(ROOT / "samples" / "demo" / f"{n}.pdf") for n in
                 ("A-strong", "B-partial", "D-blurred-page2", "C-weak")])
            page.get_by_test_id("upload-submit").click()
            expect(page.get_by_test_id("upload-report")).to_contain_text("4 accepted")
            page.get_by_test_id("upload-close").click()

            # break C while it is still waiting, so that its processing fails
            images = sorted(DATA.glob("uploads/*/*/page1.png"), key=lambda f: f.stat().st_mtime)
            broken, hidden = images[-1], images[-1].with_suffix(".hidden")
            broken.rename(hidden)

            expect(row("C-weak")).to_contain_text("Waiting in queue")
            step("queued shown")
            expect(row("A-strong")).to_contain_text("Processing", timeout=60000)
            step("processing shown")

            expect(row("B-partial")).to_contain_text("Processing", timeout=240000)
            server.kill()
            server.wait()
            server = start_server()
            page.goto(exam_url)
            expect(row("A-strong")).to_contain_text("Ready for Review")
            step("restart: sign-in, exam and finished paper persisted")

            expect(row("B-partial")).to_contain_text("Ready for Review", timeout=400000)
            step("restart: interrupted paper resumed and finished")
            expect(row("D-blurred")).to_contain_text("Waiting for you", timeout=200000)
            expect(row("D-blurred")).to_contain_text("Page 2")
            step("quality warning shown, naming the page")
            expect(row("C-weak")).to_contain_text("Failed", timeout=200000)
            expect(page.get_by_test_id("count-attention")).to_contain_text("2")
            step("failure shown, counted as needing attention")
            hidden.rename(broken)
            page.get_by_role("button", name="Retry C-weak").click()
            expect(row("C-weak")).to_contain_text("Ready for Review", timeout=300000)
            step("retry recovers the failed paper")
            page.get_by_role("button", name="Process D-blurred-page2 anyway").click()
            expect(row("D-blurred")).to_contain_text("Ready for Review", timeout=300000)
            expect(page.get_by_test_id("count-ready")).to_contain_text("4")
            step("override processes the warned paper; 4 ready for review")
            browser.close()
    finally:
        server.kill()


if __name__ == "__main__":
    main()
