"""Review reproductions."""
from app.db import SessionLocal
from app.models import Answer, Question, Submission
from app.pipeline import ocr, worker


def test_remapping_one_question_keeps_other_drafts(alice, monkeypatch):
    monkeypatch.setattr(ocr, "recognise", lambda images: ("machine text", 0.9))
    exam = alice.post("/api/exams", json={"title": "T", "course": "C", "exam_date": "2026-01-01"}).json()
    qids = [alice.post(f"/api/exams/{exam['id']}/questions", json={"number": n, "prompt": "p", "max_mark": 1}).json()["id"]
            for n in (1, 2)]
    from io import BytesIO
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (800, 1000), "white")
    for y in range(100, 900, 60):
        ImageDraw.Draw(img).text((50, y), "some sharp handwriting line " * 3, fill="black")
    buf = BytesIO()
    img.save(buf, "PNG")
    sub = alice.post(f"/api/exams/{exam['id']}/submissions", files=[("files", ("a.png", buf.getvalue()))]).json()["accepted"][0]
    full = {"page": 1, "x": 0, "y": 0, "w": 1, "h": 0.5}
    body = {"answers": [{"question_id": q, "regions": [full]} for q in qids]}
    with SessionLocal() as db:
        db.get(Submission, sub["id"]).ignore_quality = True
        db.commit()
    assert alice.put(f"/api/submissions/{sub['id']}/mapping", json=body).status_code == 200
    worker.run_pending()
    first = alice.get(f"/api/submissions/{sub['id']}").json()["answers"][0]
    assert alice.put(f"/api/answers/{first['id']}/text", json={"text": "instructor fix"}).status_code == 200
    body["answers"][1]["regions"] = [{**full, "y": 0.5}]  # only question 2 changes
    assert alice.put(f"/api/submissions/{sub['id']}/mapping", json=body).status_code == 200
    worker.run_pending()
    with SessionLocal() as db:
        assert db.get(Answer, first["id"]).edited_text == "instructor fix"
