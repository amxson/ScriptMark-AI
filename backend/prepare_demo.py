"""Seed accounts and put three processed three-question papers into the demo exam. Run with the server stopped."""
import os
import time
from pathlib import Path

os.environ["SCRIPTMARK_WORKER"] = "0"

from fastapi.testclient import TestClient

import seed
from app.main import app
from app.pipeline import worker

DEMO = Path(__file__).resolve().parents[1] / "samples" / "demo"
PRELOADED = ["A-strong.pdf", "B-partial.pdf", "C-weak.pdf"]  # the others are for uploading live


def main():
    seed.main()
    client = TestClient(app, headers={"X-Requested-With": "scriptmark"})
    client.post("/api/auth/login", json={"email": "demo@scriptmark.test", "password": seed.PASSWORD}).raise_for_status()
    exams = client.get("/api/exams").json()
    for old in exams:  # the earlier two-question demo exam
        if old["title"] == "Database Systems Quiz (demo)":
            client.delete(f"/api/exams/{old['id']}", params={"confirm_title": old["title"]}).raise_for_status()
    exam = next(e for e in exams if e["title"] == seed.DEMO_TITLE)
    start = time.time()
    client.post(f"/api/exams/{exam['id']}/submissions",
                files=[("files", (n, (DEMO / n).read_bytes())) for n in PRELOADED]).raise_for_status()
    worker.run_pending()
    for paper in client.get(f"/api/exams/{exam['id']}/submissions").json()["items"]:
        detail = client.get(f"/api/submissions/{paper['id']}").json()
        print(f"{paper['filename']}: {paper['stage']} / {paper['job_state']}")
        for a in detail["answers"]:
            print(f"  Q{a['question_number']}: {a['score']} / {a['max_mark']}  {a['ocr_text']!r}")
    print(f"processed in {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
