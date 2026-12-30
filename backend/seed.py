"""Create the demo instructor accounts and a demo exam. Safe to run repeatedly.

The demo password is read from SCRIPTMARK_DEMO_PASSWORD or the untracked file demo.env; if neither
exists, a random one is generated and written to demo.env. Local demonstration only.
"""
import os
import secrets
from pathlib import Path

from app.auth import hasher
from app.db import SessionLocal, init_db
from app.models import Exam, Question, RubricCriterion, User



def demo_password() -> str:
    name, path = "SCRIPTMARK_DEMO_PASSWORD", Path(__file__).resolve().parents[1] / "demo.env"
    if os.environ.get(name):
        return os.environ[name]
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip()
    password = secrets.token_urlsafe(9)
    path.write_text(f"{name}={password}\n", encoding="utf-8")
    return password


PASSWORD = demo_password()
ACCOUNTS = [("demo@scriptmark.test", "Demo Instructor"), ("other@scriptmark.test", "Second Instructor")]

QUESTIONS = [
    (1, "What is a primary key? Explain its main properties.", 10,
     "A primary key uniquely identifies each row in a table. Its values cannot be null. "
     "It can be a single column or a composite of several columns.",
     [("A primary key uniquely identifies each row in a table.", 4),
      ("A primary key value cannot be null.", 3),
      ("A primary key can be a single column or a combination of columns.", 3)]),
    (2, "What is a foreign key?", 5,
     "A foreign key is a column that refers to the primary key of another table. It enforces referential integrity.",
     [("A foreign key refers to the primary key of another table.", 3),
      ("A foreign key enforces referential integrity.", 2)]),
    (3, "What is RAM? Describe two of its characteristics.", 6,
     "RAM is the computer's main working memory. It is volatile, so its contents are lost when power is off. "
     "Any location can be accessed directly.",
     [("RAM is the main working memory of the computer.", 2),
      ("RAM is volatile and loses its contents without power.", 2),
      ("Any memory location can be accessed directly.", 2)]),
]
DEMO_TITLE = "Computing Fundamentals Exam (demo)"


def main():
    init_db()
    with SessionLocal() as db:
        for email, name in ACCOUNTS:
            if not db.query(User).filter_by(email=email).first():
                db.add(User(email=email, name=name, password_hash=hasher.hash(PASSWORD)))
        db.commit()
        owner = db.query(User).filter_by(email=ACCOUNTS[0][0]).one()
        if not db.query(Exam).filter_by(owner_id=owner.id, title=DEMO_TITLE).first():
            exam = Exam(owner_id=owner.id, title=DEMO_TITLE, course="Computing Fundamentals",
                        exam_date="2026-12-30")
            exam.questions = [Question(number=n, prompt=p, max_mark=m, model_answer=a,
                                       criteria=[RubricCriterion(description=d, weight=w) for d, w in c])
                              for n, p, m, a, c in QUESTIONS]
            db.add(exam)
            db.commit()
    print(f"Demo sign-in: {ACCOUNTS[0][0]} / {PASSWORD}")


if __name__ == "__main__":
    main()
