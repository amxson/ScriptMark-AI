"""One dedicated account for the teacher, with the demo exam. Use a separate data folder for a public server.

Set SCRIPTMARK_DATA and SCRIPTMARK_TEACHER_PASSWORD (10+ characters) before running.
"""
import os

from app.auth import hasher
from app.db import SessionLocal, init_db
from app.models import Exam, Question, RubricCriterion, User
from seed import DEMO_TITLE, QUESTIONS

EMAIL = "teacher@scriptmark.test"


def main():
    password = os.environ.get("SCRIPTMARK_TEACHER_PASSWORD", "")
    if len(password) < 10:
        raise SystemExit("Set SCRIPTMARK_TEACHER_PASSWORD to at least 10 characters.")
    init_db()
    with SessionLocal() as db:
        user = db.query(User).filter_by(email=EMAIL).first()
        if not user:
            user = User(email=EMAIL, name="Course Teacher", password_hash="")
            db.add(user)
        user.password_hash = hasher.hash(password)
        db.commit()
        if not db.query(Exam).filter_by(owner_id=user.id, title=DEMO_TITLE).first():
            exam = Exam(owner_id=user.id, title=DEMO_TITLE, course="Computing Fundamentals", exam_date="2026-12-30")
            exam.questions = [Question(number=n, prompt=p, max_mark=m, model_answer=a,
                                       criteria=[RubricCriterion(description=d, weight=w) for d, w in c])
                              for n, p, m, a, c in QUESTIONS]
            db.add(exam)
            db.commit()
    print(f"Teacher account ready: {EMAIL}")


if __name__ == "__main__":
    main()
