"""Independent edge-case tests. Failing tests here are reproductions of bugs."""
import io

import pytest
from PIL import Image

from app.db import SessionLocal
from app.models import Submission
from app.pipeline import ocr, quality, worker

from test_pipeline import page, png


@pytest.fixture(autouse=True)
def fake_engines(monkeypatch):
    monkeypatch.setenv("SCRIPTMARK_OCR", "windows")
    monkeypatch.setenv("SCRIPTMARK_SCORER", "lexical")
    monkeypatch.setattr(ocr, "recognise", lambda images: ("Oxygen is released", None))
    monkeypatch.setattr(ocr, "looks_upside_down", lambda img: False)
    worker.run_pending()


QUESTION = {"number": 1, "prompt": "p", "max_mark": 2, "model_answer": "Oxygen is released.",
            "criteria": [{"description": "Oxygen is released", "weight": 2}]}


def make_exam(c, n=1, title="T"):
    exam = c.post("/api/exams", json={"title": title, "course": "C", "exam_date": "2026-01-01"}).json()["id"]
    qs = [c.post(f"/api/exams/{exam}/questions", json=QUESTION | {"number": i}).json()["id"] for i in range(1, n + 1)]
    return exam, qs


def up(c, exam, name="s.png", data=None):
    return c.post(f"/api/exams/{exam}/submissions", files=[("files", (name, data or png(page())))])


def get(c, sid):
    return c.get(f"/api/submissions/{sid}").json()


REGION = {"page": 1, "x": 0, "y": 0, "w": 1, "h": 0.5}


# ---- ownership ----
def test_second_instructor_is_locked_out(alice, bob):
    exam, (q,) = make_exam(alice)
    sid = up(alice, exam).json()["accepted"][0]["id"]
    worker.run_pending()
    d = get(alice, sid)
    pid, aid = d["pages"][0]["id"], d["answers"][0]["id"]
    body = {"title": "x", "course": "y", "exam_date": "2026-01-01"}
    calls = [
        ("get", f"/api/exams/{exam}", None), ("put", f"/api/exams/{exam}", body),
        ("delete", f"/api/exams/{exam}?confirm_title=T", None),
        ("post", f"/api/exams/{exam}/questions", QUESTION | {"number": 9}),
        ("put", f"/api/questions/{q}", QUESTION), ("delete", f"/api/questions/{q}", None),
        ("get", f"/api/exams/{exam}/submissions", None), ("get", f"/api/submissions/{sid}", None),
        ("get", f"/api/pages/{pid}/image", None),
        ("put", f"/api/submissions/{sid}/mapping", {"answers": [{"question_id": q, "regions": [REGION]}]}),
        ("post", f"/api/submissions/{sid}/retry", None), ("post", f"/api/submissions/{sid}/process-anyway", None),
        ("delete", f"/api/submissions/{sid}", None),
        ("put", f"/api/answers/{aid}/text", {"text": "x"}), ("post", f"/api/answers/{aid}/rescore", None),
    ]
    for method, url, json in calls:
        r = bob.request(method.upper(), url, json=json)
        assert r.status_code == 404, (method, url, r.status_code)
    assert bob.post(f"/api/exams/{exam}/submissions", files=[("files", ("a.png", png(page())))]).status_code == 404
    assert bob.get("/api/exams").json() == []
    # foreign question id in bob's own mapping
    bexam, _ = make_exam(bob, title="B")
    bsid = up(bob, bexam).json()["accepted"][0]["id"]
    worker.run_pending()
    r = bob.put(f"/api/submissions/{bsid}/mapping", json={"answers": [{"question_id": q, "regions": [REGION]}]})
    assert r.status_code == 400


# ---- uploads / mapping validation ----
def test_upload_and_mapping_edges(alice):
    exam, (q,) = make_exam(alice)
    pages = io.BytesIO()
    white = Image.new("RGB", (100, 100), "white")
    white.save(pages, "PDF", save_all=True, append_images=[white] * quality.MAX_PDF_PAGES)
    for name, data in [("x.pdf", b"%PDF-1.7 junk"), ("x.png", b"\x89PNG\r\n\x1a\njunk"),
                       ("x.jpg", b"GIF89a...."), ("many.pdf", pages.getvalue()), ("e.png", b"")]:
        r = alice.post(f"/api/exams/{exam}/submissions", files=[("files", (name, data, "image/png"))])
        assert r.status_code == 200 and len(r.json()["rejected"]) == 1, (name, r.text)
    sub = up(alice, exam, "..\\..\\evil/../.png").json()["accepted"][0]
    assert up(alice, exam).json()["duplicates"]
    assert alice.delete(f"/api/submissions/{sub['id']}").status_code == 200
    sid = up(alice, exam, "a" * 400 + ".png").json()["accepted"][0]["id"]
    for bad in ({"page": 2}, {"x": 0.9, "w": 0.5}, {"w": 0}, {"x": -1}):
        r = alice.put(f"/api/submissions/{sid}/mapping",
                      json={"answers": [{"question_id": q, "regions": [REGION | bad]}]})
        assert r.status_code in (400, 422), bad


# ---- stale scores ----
def test_remap_then_ocr_failure_must_not_keep_ready_score(alice, monkeypatch):
    exam, (q,) = make_exam(alice)
    sid = up(alice, exam).json()["accepted"][0]["id"]
    worker.run_pending()

    def broken(_):
        raise RuntimeError("down")
    monkeypatch.setattr(ocr, "recognise", broken)
    alice.put(f"/api/submissions/{sid}/mapping", json={"answers": [{"question_id": q, "regions": [REGION]}]})
    worker.run_pending()
    d = get(alice, sid)
    assert d["job_state"] == "failed"
    a = d["answers"][0]
    assert a["score_status"] != "ready", (a["score_status"], a["score"], a["regions"], d["scores"])


def test_rubric_edit_while_scoring_leaves_score_stale(alice, monkeypatch):
    from app.pipeline import scoring
    exam, (q,) = make_exam(alice)
    sid = up(alice, exam).json()["accepted"][0]["id"]
    real = scoring.score_answer

    def edit_midway(question, text):
        result = real(question, text)
        new = QUESTION | {"criteria": [{"description": "Carbon is fixed", "weight": 2}]}
        assert alice.put(f"/api/questions/{q}", json=new).status_code == 200
        return result
    monkeypatch.setattr(scoring, "score_answer", edit_midway)
    worker.run_pending()
    a = get(alice, sid)["answers"][0]
    assert a["score_status"] != "ready", a


# ---- deletion during processing ----
@pytest.mark.parametrize("what", ["exam", "question", "paper"])
def test_delete_while_processing(alice, monkeypatch, what):
    exam, qs = make_exam(alice, 2)
    data = io.BytesIO()
    im = page()
    im.save(data, "PDF", save_all=True, append_images=[im.copy()])
    sid = up(alice, exam, "two.pdf", data.getvalue()).json()["accepted"][0]["id"]
    codes = []

    def slow(_):
        if not codes:
            url = {"exam": f"/api/exams/{exam}?confirm_title=T", "question": f"/api/questions/{qs[1]}",
                   "paper": f"/api/submissions/{sid}"}[what]
            codes.append(alice.delete(url).status_code)
        return "Oxygen is released", None
    monkeypatch.setattr(ocr, "recognise", slow)
    worker.run_pending()
    assert codes == [409 if what == "paper" else 200]
    if what != "exam":
        d = get(alice, sid)
        assert d["job_state"] == "idle", (d["job_state"], d["stage"], d["message"])


# ---- quality warnings ----
def test_retry_does_not_silently_clear_tilt_warning(alice):
    exam, _ = make_exam(alice)
    tilted = page().rotate(11, fillcolor="white", expand=False)
    sid = up(alice, exam, "t.png", png(tilted)).json()["accepted"][0]["id"]
    worker.run_pending()
    before = get(alice, sid)
    assert before["job_state"] == "blocked" and before["warnings"], before
    alice.post(f"/api/submissions/{sid}/process-anyway")
    worker.run_pending()
    after = get(alice, sid)
    assert after["warnings"], "override erased the warning: " + str(after["warnings"])


def test_worker_starts_and_recovers_running_jobs(alice, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    exam, _ = make_exam(alice)
    sid = up(alice, exam).json()["accepted"][0]["id"]
    assert str(worker.claim()) == sid
    started = []
    monkeypatch.setenv("SCRIPTMARK_WORKER", "1")
    monkeypatch.setattr(worker, "start", lambda: started.append(1))
    with TestClient(app):
        pass
    assert started
    worker.reset_interrupted()
    with SessionLocal() as db:
        assert db.get(Submission, sid).job_state == "queued"


def test_non_finite_numbers_are_a_422_not_a_crash(alice):
    exam, _ = make_exam(alice)
    body = '{"number":5,"prompt":"p","max_mark":1e999}'
    r = alice.post(f"/api/exams/{exam}/questions", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_retry_alone_must_not_bypass_quality_block(alice):
    exam, _ = make_exam(alice)
    sid = up(alice, exam, "t.png", png(page().rotate(11, fillcolor="white"))).json()["accepted"][0]["id"]
    worker.run_pending()
    assert get(alice, sid)["job_state"] == "blocked"
    alice.post(f"/api/submissions/{sid}/retry")
    worker.run_pending()
    assert get(alice, sid)["job_state"] == "blocked"


def test_flush_error_does_not_leave_job_running(alice, monkeypatch):
    exam, qs = make_exam(alice, 2)
    data = io.BytesIO()
    page().save(data, "PDF", save_all=True, append_images=[page()])
    sid = up(alice, exam, "two.pdf", data.getvalue()).json()["accepted"][0]["id"]

    def delete_midway(_):
        alice.delete(f"/api/questions/{qs[1]}")
        return "Oxygen is released", None
    monkeypatch.setattr(ocr, "recognise", delete_midway)
    try:
        worker.run_pending()
    except Exception:
        pass
    assert get(alice, sid)["job_state"] != "running"
    assert alice.delete(f"/api/submissions/{sid}").status_code == 200
