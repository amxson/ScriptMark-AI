"""The database follows the design document's ERD."""
from sqlalchemy import inspect

from app.db import SessionLocal, engine
from app.models import AuditLog, Exam, ModelAnswer, OcrResult, Question, RubricCriterion, ScoreRecommendation, User
from test_submissions import client, make_exam, page, png, upload  # noqa: F401  (client is a fixture)

ERD = {
    "users": "id full_name email password_hash role created_at",
    "exams": "id instructor_id title course_name exam_date status total_mark",
    "questions": "id exam_id question_number prompt_text maximum_mark",
    "model_answers": "id question_id reference_text version updated_at",
    "rubric_criteria": "id question_id description weight version",
    "submission_papers": "id exam_id student_ref status source_version last_error",
    "page_images": "id paper_id page_number original_path processed_path blur_score darkness_ratio skew_angle",
    "ocr_results": "id page_id question_id raw_text confidence model_version is_current",
    "score_recommendations": "id paper_id question_id recommended_score explanation ocr_version rubric_version is_stale",
    "audit_logs": "id user_id entity_type entity_id action created_at",
}


def test_tables_and_columns_match_the_erd():
    found = inspect(engine)
    assert engine.dialect.name == "postgresql"
    for table, columns in ERD.items():
        have = {c["name"] for c in found.get_columns(table)}
        assert set(columns.split()) <= have, f"{table} lacks {set(columns.split()) - have}"
        assert str(next(c["type"] for c in found.get_columns(table) if c["name"] == "id")) == "UUID"


def test_exam_total_status_and_model_answer_are_stored(alice):
    exam = alice.post("/api/exams", json={"title": "T", "course": "C", "exam_date": "2027-01-01"}).json()
    body = {"number": 1, "prompt": "Q", "max_mark": 5, "model_answer": "first",
            "criteria": [{"description": "b", "weight": 2}, {"description": "a", "weight": 3}]}
    q = alice.post(f"/api/exams/{exam['id']}/questions", json=body).json()
    assert [c["description"] for c in q["criteria"]] == ["b", "a"]  # order kept
    with SessionLocal() as db:
        row = db.query(Exam).one()
        assert (row.status, row.total_mark) == ("Ready", 5)
        assert (db.query(ModelAnswer).one().version, db.query(ModelAnswer).one().reference_text) == (1, "first")
    alice.put(f"/api/questions/{q['id']}", json=body | {"model_answer": "second", "max_mark": 7})
    with SessionLocal() as db:
        assert (db.query(Exam).one().status, db.query(Exam).one().total_mark) == ("Draft", 7)
        assert (db.query(ModelAnswer).one().version, db.query(ModelAnswer).count()) == (2, 1)
        assert {c.version for c in db.query(RubricCriterion)} == {2}
    alice.delete(f"/api/questions/{q['id']}")
    with SessionLocal() as db:
        assert (db.query(Exam).one().total_mark, db.query(ModelAnswer).count()) == (0, 0)
        actions = [(a.entity_type, a.action) for a in db.query(AuditLog).order_by(AuditLog.created_at)]
    assert actions == [("exam", "CREATE"), ("question", "CREATE"), ("question", "UPDATE"), ("question", "DELETE")]


def test_exam_built_directly_gets_its_total():
    with SessionLocal() as db:
        user = db.query(User).first()
        exam = Exam(owner_id=user.id, title="S", course="C", exam_date="2027-01-01")
        exam.questions = [Question(number=1, prompt="p", max_mark=4, model_answer="m",
                                   criteria=[RubricCriterion(description=d, weight=2) for d in ("x", "y")])]
        db.add(exam)
        db.commit()
        db.expire_all()
        assert (exam.total_mark, exam.status) == (4, "Ready")
        assert [c.position for c in exam.questions[0].criteria] == [0, 1]


def test_readings_and_recommendations_are_rows(client):
    from app.pipeline import worker
    exam = make_exam(client)
    sid = upload(client, exam, ("s1.png", png(page())))["accepted"][0]["id"]
    worker.run_pending()
    paper = client.get(f"/api/submissions/{sid}").json()
    with SessionLocal() as db:
        assert db.query(OcrResult).filter_by(is_current=True).count() == len(paper["answers"])
        for r in db.query(ScoreRecommendation):
            assert 0 <= r.score <= r.max_mark


def test_opening_a_quality_checked_paper_reads_it_at_once(client):
    from app.db import SessionLocal as _  # noqa: F401
    from app import db as database
    from app.models import Submission
    from app.pipeline import worker
    exam = make_exam(client)
    sid = upload(client, exam, ("s1.png", png(page())))["accepted"][0]["id"]
    with database.SessionLocal() as db:  # checked, but its turn in the queue has not come
        sub = db.query(Submission).one()
        worker._quality(db, sub)
        db.commit()
    opened = client.get(f"/api/submissions/{sid}").json()
    assert (opened["stage"], opened["job_state"]) == ("ready_for_review", "idle")
    assert opened["answers"][0]["ocr_text"]


def test_recognition_timeout_is_a_failure_that_can_be_retried(client, monkeypatch):
    from app.pipeline import ocr, worker

    def slow(_images):
        raise ocr.OcrTimeout("too slow")

    monkeypatch.setattr(ocr, "recognise", slow)
    exam = make_exam(client)
    sid = upload(client, exam, ("s1.png", png(page())))["accepted"][0]["id"]
    worker.run_pending()
    paper = client.get(f"/api/submissions/{sid}").json()
    assert (paper["stage"], paper["job_state"]) == ("quality_checked", "failed")
    assert "timed out" in paper["message"]
