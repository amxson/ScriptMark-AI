"""AT-01 to AT-05."""
from fastapi.testclient import TestClient

from app.main import app
from conftest import PASSWORD

EXAM = {"title": "Midterm", "course": "Databases", "exam_date": "2026-12-30"}


def question(number, mark, weights, answer="Model answer."):
    return {"number": number, "prompt": f"Question {number}", "max_mark": mark, "model_answer": answer,
            "criteria": [{"description": f"Point {i}", "weight": w} for i, w in enumerate(weights)]}


def test_at01_sign_in_and_ownership(alice, bob):
    anon = TestClient(app, headers={"X-Requested-With": "scriptmark"})
    assert anon.get("/api/exams").status_code == 401
    wrong = anon.post("/api/auth/login", json={"email": "a@test.local", "password": "nope"})
    unknown = anon.post("/api/auth/login", json={"email": "x@test.local", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()

    exam = alice.post("/api/exams", json=EXAM).json()
    q = alice.post(f"/api/exams/{exam['id']}/questions", json=question(1, 10, [10])).json()
    assert bob.get("/api/exams").json() == []
    assert bob.get(f"/api/exams/{exam['id']}").status_code == 404
    assert bob.put(f"/api/exams/{exam['id']}", json=EXAM).status_code == 404
    assert bob.put(f"/api/questions/{q['id']}", json=question(1, 5, [5])).status_code == 404
    assert bob.delete(f"/api/exams/{exam['id']}?confirm_title=Midterm").status_code == 404
    assert bob.get(f"/api/exams/{exam['id']}/submissions").status_code == 404


def test_at01_lockout_after_five_failures():
    anon = TestClient(app, headers={"X-Requested-With": "scriptmark"})
    for _ in range(5):
        anon.post("/api/auth/login", json={"email": "a@test.local", "password": "nope"})
    assert anon.post("/api/auth/login", json={"email": "a@test.local", "password": PASSWORD}).status_code == 429


def test_logout_and_csrf_header(alice):
    assert TestClient(app).post("/api/exams", json=EXAM).status_code == 403
    alice.post("/api/auth/logout")
    assert alice.get("/api/exams").status_code == 401


def test_at02_create_edit_delete_with_confirmation(alice):
    exam = alice.post("/api/exams", json=EXAM).json()
    assert alice.post("/api/exams", json=EXAM).status_code == 409
    assert alice.post("/api/exams", json=EXAM | {"title": "  "}).status_code == 422
    assert alice.post("/api/exams", json=EXAM | {"exam_date": "yesterday"}).status_code == 422
    assert alice.put(f"/api/exams/{exam['id']}", json=EXAM | {"title": "Final"}).json()["title"] == "Final"
    assert alice.delete(f"/api/exams/{exam['id']}").status_code == 400
    assert alice.delete(f"/api/exams/{exam['id']}?confirm_title=Final").status_code == 200
    assert alice.get(f"/api/exams/{exam['id']}").status_code == 404


def test_at03_total_follows_questions(alice):
    exam = alice.post("/api/exams", json=EXAM).json()
    url = f"/api/exams/{exam['id']}"
    ids = [alice.post(f"{url}/questions", json=question(n, m, [m])).json()["id"]
           for n, m in ((1, 10), (2, 15), (3, 5))]
    assert alice.get(url).json()["total_mark"] == 30
    alice.put(f"/api/questions/{ids[1]}", json=question(2, 20, [20]))
    assert alice.get(url).json()["total_mark"] == 35
    alice.delete(f"/api/questions/{ids[2]}")
    assert alice.get(url).json()["total_mark"] == 30
    assert alice.post(f"{url}/questions", json=question(1, 5, [5])).status_code == 409
    assert alice.post(f"{url}/questions", json=question(9, 0, [1])).status_code == 422


def test_at04_model_answer_is_edited_in_place(alice):
    exam = alice.post("/api/exams", json=EXAM).json()
    q = alice.post(f"/api/exams/{exam['id']}/questions", json=question(1, 10, [10], answer="")).json()
    assert not q["complete"] and "Model answer is missing." in q["problems"]
    q = alice.put(f"/api/questions/{q['id']}", json=question(1, 10, [10], answer="Updated.")).json()
    assert q["model_answer"] == "Updated." and q["complete"]


def test_at05_rubric_mismatch(alice):
    exam = alice.post("/api/exams", json=EXAM).json()
    url = f"/api/exams/{exam['id']}"
    q = alice.post(f"{url}/questions", json=question(1, 10, [4, 3, 2])).json()
    assert q["rubric_total"] == 9 and not q["complete"]
    assert alice.get(url).json()["status"] == "draft"
    assert alice.put(f"/api/questions/{q['id']}", json=question(1, 10, [4, 3, 3])).json()["complete"]
    assert alice.get(url).json()["status"] == "ready"
    assert not alice.put(f"/api/questions/{q['id']}", json=question(1, 10, [4, 4, 3])).json()["complete"]
