"""US-02 to US-05: exams, questions, model answers, weighted rubrics."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from .auth import current_user
from .db import get_db
from .models import Answer, Exam, Question, RubricCriterion, Submission, User, audit, now

router = APIRouter(prefix="/api")


def owned_exam(exam_id: uuid.UUID, user: User, db: Session) -> Exam:
    exam = db.get(Exam, exam_id)
    # Same answer for "missing" and "not yours", so ids cannot be probed.
    if not exam or exam.deleted_at or exam.owner_id != user.id:
        raise HTTPException(404, "Exam not found.")
    return exam


def owned_question(question_id: uuid.UUID, user: User, db: Session) -> Question:
    q = db.get(Question, question_id)
    if not q:
        raise HTTPException(404, "Question not found.")
    owned_exam(q.exam_id, user, db)
    return q


def question_problems(q: Question) -> list[str]:
    problems = []
    if not q.model_answer.strip():
        problems.append("Model answer is missing.")
    if not q.criteria:
        problems.append("Add at least one rubric criterion.")
    else:
        total = round(sum(c.weight for c in q.criteria), 4)
        if total != round(q.max_mark, 4):
            problems.append(f"Rubric totals {total:g} but the question is worth {q.max_mark:g}.")
    return problems


def question_json(q: Question):
    problems = question_problems(q)
    return {
        "id": q.id, "number": q.number, "prompt": q.prompt, "max_mark": q.max_mark,
        "model_answer": q.model_answer,
        "criteria": [{"id": c.id, "description": c.description, "weight": c.weight} for c in q.criteria],
        "rubric_total": round(sum(c.weight for c in q.criteria), 4),
        "complete": not problems, "problems": problems,
    }


def exam_json(exam: Exam, detail=False):
    data = {
        "id": exam.id, "title": exam.title, "course": exam.course, "exam_date": exam.exam_date,
        "total_mark": round(sum(q.max_mark for q in exam.questions), 4),
        "question_count": len(exam.questions),
        "status": "ready" if exam.questions and not any(question_problems(q) for q in exam.questions) else "draft",
    }
    if detail:
        data["questions"] = [question_json(q) for q in exam.questions]
    return data


class ExamIn(BaseModel):
    title: str = Field(max_length=200)
    course: str = Field(max_length=200)
    exam_date: str

    @field_validator("title", "course")
    @classmethod
    def nonblank(cls, v):
        if not v.strip():
            raise ValueError("must not be blank")
        return v.strip()

    @field_validator("exam_date")
    @classmethod
    def valid_date(cls, v):
        date.fromisoformat(v)
        return v


def _unique_title(db, user, body: ExamIn, exam_id=None):
    q = db.query(Exam).filter(Exam.owner_id == user.id, Exam.deleted_at.is_(None),
                              Exam.title == body.title, Exam.course == body.course)
    if exam_id:
        q = q.filter(Exam.id != exam_id)
    if q.first():
        raise HTTPException(409, "An exam with this title already exists for this course.")


@router.get("/exams")
def list_exams(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Exam).filter(Exam.owner_id == user.id, Exam.deleted_at.is_(None)).order_by(Exam.created_at.desc())
    return [exam_json(e) | {"paper_count": db.query(Submission).filter_by(exam_id=e.id).count()} for e in rows]


@router.post("/exams", status_code=201)
def create_exam(body: ExamIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _unique_title(db, user, body)
    exam = Exam(owner_id=user.id, **body.model_dump())
    db.add(exam)
    db.flush()
    audit(db, user, "exam", exam.id, "CREATE")
    db.commit()
    return exam_json(exam, detail=True)


@router.get("/exams/{exam_id}")
def get_exam(exam_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return exam_json(owned_exam(exam_id, user, db), detail=True)


@router.put("/exams/{exam_id}")
def update_exam(exam_id: uuid.UUID, body: ExamIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    exam = owned_exam(exam_id, user, db)
    _unique_title(db, user, body, exam_id)
    exam.title, exam.course, exam.exam_date = body.title, body.course, body.exam_date
    audit(db, user, "exam", exam.id, "UPDATE")
    db.commit()
    return exam_json(exam, detail=True)


@router.delete("/exams/{exam_id}")
def delete_exam(exam_id: uuid.UUID, confirm_title: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    exam = owned_exam(exam_id, user, db)
    if confirm_title != exam.title:
        raise HTTPException(400, "Type the exam title exactly to confirm deletion.")
    exam.deleted_at = now()  # soft delete: original scans are preserved
    audit(db, user, "exam", exam.id, "DELETE")
    db.commit()
    return {"ok": True}


class CriterionIn(BaseModel):
    description: str
    weight: float = Field(gt=0, le=1000)

    @field_validator("description")
    @classmethod
    def nonblank(cls, v):
        if not v.strip():
            raise ValueError("must not be blank")
        return v.strip()


class QuestionIn(BaseModel):
    number: int = Field(gt=0)
    prompt: str
    max_mark: float = Field(gt=0, le=1000, allow_inf_nan=False)
    model_answer: str = ""
    criteria: list[CriterionIn] = []

    @field_validator("prompt")
    @classmethod
    def nonblank(cls, v):
        if not v.strip():
            raise ValueError("must not be blank")
        return v.strip()


def _apply(db: Session, q: Question, body: QuestionIn):
    clash = db.query(Question).filter(Question.exam_id == q.exam_id, Question.number == body.number)
    if q.id:
        clash = clash.filter(Question.id != q.id)
    with db.no_autoflush:
        if clash.first():
            raise HTTPException(409, f"Question {body.number} already exists in this exam.")
    q.number, q.prompt, q.max_mark = body.number, body.prompt, body.max_mark
    q.model_answer = body.model_answer.strip()
    version = max((c.version for c in q.criteria), default=0) + 1
    q.criteria = [RubricCriterion(description=c.description, weight=c.weight, position=i, version=version)
                  for i, c in enumerate(body.criteria)]


def _mark_stale(db: Session, question_id: int):
    """Scoring inputs changed: an existing recommendation no longer applies."""
    for answer in db.query(Answer).filter(Answer.question_id == question_id,
                                          Answer.score_status.in_(["ready", "unavailable"])):
        answer.mark_stale()


@router.post("/exams/{exam_id}/questions", status_code=201)
def add_question(exam_id: uuid.UUID, body: QuestionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned_exam(exam_id, user, db)
    q = Question(exam_id=exam_id)
    _apply(db, q, body)
    db.add(q)
    db.flush()
    audit(db, user, "question", q.id, "CREATE")
    db.commit()
    return question_json(q)


@router.put("/questions/{question_id}")
def update_question(question_id: uuid.UUID, body: QuestionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = owned_question(question_id, user, db)
    _apply(db, q, body)
    _mark_stale(db, q.id)
    audit(db, user, "question", q.id, "UPDATE")
    db.commit()
    return question_json(q)


@router.delete("/questions/{question_id}")
def delete_question(question_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = owned_question(question_id, user, db)
    db.query(Answer).filter_by(question_id=q.id).delete()
    db.info.setdefault("exams", set()).add(q.exam_id)
    audit(db, user, "question", q.id, "DELETE")
    db.delete(q)
    db.commit()
    return {"ok": True}
