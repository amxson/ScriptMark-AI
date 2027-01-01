"""Replacing a flagged scan keeps one paper per student."""
import io

from PIL import Image, ImageDraw

from app import db as database
from app.models import Submission


def png(text, dark=False):
    img = Image.new("RGB", (1200, 1600), (40, 40, 40) if dark else "white")
    draw = ImageDraw.Draw(img)
    for row in range(12):
        draw.text((100, 120 + row * 90), f"{text} line {row} " * 3, fill="black")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def setup_paper(client):
    exam = client.post("/api/exams", json={"title": "T", "course": "C", "exam_date": "2027-01-01"}).json()
    client.post(f"/api/exams/{exam['id']}/questions", json={
        "number": 1, "prompt": "Q", "max_mark": 2, "model_answer": "A",
        "criteria": [{"description": "point", "weight": 2}]})
    report = client.post(f"/api/exams/{exam['id']}/submissions",
                         files=[("files", ("stu-1.png", png("first", dark=True), "image/png"))]).json()
    return exam["id"], report["accepted"][0]["id"]


def replace(client, sid, data, name="rescan.png"):
    return client.post(f"/api/submissions/{sid}/replace", files={"file": (name, data, "image/png")})


def test_replace_keeps_one_paper_and_its_student_label(alice):
    exam_id, sid = setup_paper(alice)
    old = alice.get(f"/api/submissions/{sid}").json()
    def folder():
        with database.SessionLocal() as db:
            return (database.DATA_DIR / db.get(Submission, sid).file_path).parent

    before = folder()
    res = replace(alice, sid, png("second"))
    assert res.status_code == 200, res.text
    new = alice.get(f"/api/submissions/{sid}").json()
    assert alice.get(f"/api/exams/{exam_id}/submissions").json()["counts"]["total"] == 1
    assert (new["label"], new["filename"]) == ("stu-1", "rescan.png")
    assert (new["stage"], new["job_state"], new["warnings"]) == ("uploaded", "queued", [])
    assert len(new["answers"]) == 1 and new["answers"][0]["ocr_text"] is None
    assert new["updated_at"] >= old["updated_at"]
    assert alice.get(f"/api/pages/{new['pages'][0]['id']}/image").status_code == 200
    assert folder() != before and not before.exists()  # old files removed


def test_replace_refuses_same_other_and_bad_files(alice):
    exam_id, sid = setup_paper(alice)
    other = png("other")
    alice.post(f"/api/exams/{exam_id}/submissions", files=[("files", ("stu-2.png", other, "image/png"))])
    assert replace(alice, sid, png("first", dark=True)).status_code == 409
    assert replace(alice, sid, other).status_code == 409
    assert replace(alice, sid, b"plain text", "notes.txt").status_code == 400
    assert alice.get(f"/api/submissions/{sid}").json()["filename"] == "stu-1.png"


def test_replace_is_private(alice, bob):
    _, sid = setup_paper(alice)
    assert replace(bob, sid, png("second")).status_code == 404
