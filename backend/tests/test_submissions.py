import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import db as database
from app.models import Submission, User
from app.pipeline import ocr, worker

from test_pipeline import page, png

H = {"X-Requested-With": "scriptmark"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    from app.auth import hasher
    from app.main import app
    engine = create_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}", connect_args={"check_same_thread": False})
    database.Base.metadata.create_all(engine)
    make = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(database, "SessionLocal", make)
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setenv("SCRIPTMARK_WORKER", "0")
    monkeypatch.setenv("SCRIPTMARK_SCORER", "lexical")
    monkeypatch.setattr(ocr, "recognise", lambda images: ("Oxygen is released", None))
    monkeypatch.setattr(ocr, "looks_upside_down", lambda img: False)
    with make() as s:
        for email in ("a@x.test", "b@x.test"):
            s.add(User(email=email, name="T", password_hash=hasher.hash("test-pass-1")))
        s.commit()
    with TestClient(app, headers=H) as c:
        login(c, "a@x.test")
        yield c


def login(c, email):
    assert c.post("/api/auth/login", json={"email": email, "password": "test-pass-1"}).status_code == 200


def make_exam(c, questions=1):
    exam = c.post("/api/exams", json={"title": "T", "course": "C", "exam_date": "2026-01-01"}).json()["id"]
    for n in range(1, questions + 1):
        r = c.post(f"/api/exams/{exam}/questions", json={
            "number": n, "prompt": "p", "max_mark": 2, "model_answer": "Oxygen is released.",
            "criteria": [{"description": "Oxygen is released", "weight": 2}]})
        assert r.status_code == 201
    return exam


def upload(c, exam, *files):
    return c.post(f"/api/exams/{exam}/submissions", files=[("files", f) for f in files]).json()


def test_upload_process_review(client):
    exam = make_exam(client)
    good = png(page())
    blank = png(Image.new("RGB", (900, 1200), "white"))
    res = upload(client, exam, ("s1.png", good), ("again.png", good), ("notes.pdf", b"text"), ("s2.png", blank))
    assert [s["label"] for s in res["accepted"]] == ["s1", "s2"]
    assert res["duplicates"] == [{"filename": "again.png"}] and res["rejected"][0]["filename"] == "notes.pdf"
    worker.run_pending()
    listing = client.get(f"/api/exams/{exam}/submissions").json()
    assert listing["counts"] == {"total": 2, "ready": 1, "processing": 0, "attention": 1}
    first, second = listing["items"]
    assert first["stage"] == "ready_for_review" and first["scores"]["score"] == 2
    assert (second["job_state"], second["stage"]) == ("blocked", "uploaded")
    assert second["warnings"][0]["code"] == "blank"

    detail = client.get(f"/api/submissions/{first['id']}").json()
    assert detail["next_id"] == second["id"]
    assert client.get(f"/api/pages/{detail['pages'][0]['id']}/image").headers["content-type"] == "image/png"
    answer = detail["answers"][0]
    edited = client.put(f"/api/answers/{answer['id']}/text", json={"text": "nothing"}).json()
    assert edited["score_status"] == "stale" and edited["ocr_text"] == "Oxygen is released"
    assert client.post(f"/api/answers/{answer['id']}/rescore").json()["score"] == 0

    assert client.post(f"/api/submissions/{second['id']}/process-anyway").status_code == 200
    worker.run_pending()
    assert client.get(f"/api/submissions/{second['id']}").json()["stage"] == "ready_for_review"

    login(client, "b@x.test")
    for url in (f"/api/submissions/{first['id']}", f"/api/pages/{detail['pages'][0]['id']}/image",
                f"/api/exams/{exam}/submissions"):
        assert client.get(url).status_code == 404


def test_mapping_and_failure_retry(client, monkeypatch):
    exam = make_exam(client, questions=2)
    sub = upload(client, exam, ("s1.png", png(page())))["accepted"][0]
    assert sub["needs_mapping"]
    worker.run_pending()
    detail = client.get(f"/api/submissions/{sub['id']}").json()
    assert (detail["job_state"], detail["stage"]) == ("blocked", "quality_checked")
    qs = [q["id"] for q in client.get(f"/api/exams/{exam}").json()["questions"]]

    def broken(_):
        raise RuntimeError("engine down")
    monkeypatch.setattr(ocr, "recognise", broken)
    region = {"page": 1, "x": 0, "y": 0, "w": 1, "h": 0.5}
    body = {"answers": [{"question_id": q, "regions": [region]} for q in qs]}
    assert client.put(f"/api/submissions/{sub['id']}/mapping", json=body).status_code == 200
    worker.run_pending()
    failed = client.get(f"/api/submissions/{sub['id']}").json()
    assert (failed["job_state"], failed["stage"]) == ("failed", "quality_checked")
    assert failed["answers"][0]["score"] is None
    monkeypatch.setattr(ocr, "recognise", lambda _: ("", None))
    client.post(f"/api/submissions/{sub['id']}/retry")
    worker.run_pending()
    done = client.get(f"/api/submissions/{sub['id']}").json()
    assert done["stage"] == "ready_for_review"
    assert [a["score_status"] for a in done["answers"]] == ["no_text", "no_text"]


def test_interrupted_jobs_are_requeued(client):
    exam = make_exam(client)
    sub = upload(client, exam, ("s1.png", png(page())))["accepted"][0]
    assert worker.claim() == sub["id"] and worker.claim() is None
    worker.reset_interrupted()
    assert worker.claim() == sub["id"]
