"""Shared data model. Every module uses these tables."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# Submission lifecycle (last successful step). Failures are recorded separately in job_state.
STAGES = ("uploaded", "quality_checked", "ocr_extracted", "ready_for_review")
JOB_STATES = ("queued", "running", "idle", "failed", "blocked")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuthSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Exam(Base):
    __tablename__ = "exams"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    course: Mapped[str] = mapped_column(String(200))
    exam_date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    questions: Mapped[list["Question"]] = relationship(back_populates="exam", cascade="all, delete-orphan", order_by="Question.number")


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (UniqueConstraint("exam_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    prompt: Mapped[str] = mapped_column(Text)
    max_mark: Mapped[float] = mapped_column(Float)
    model_answer: Mapped[str] = mapped_column(Text, default="")  # one active model answer per question
    exam: Mapped[Exam] = relationship(back_populates="questions")
    criteria: Mapped[list["RubricCriterion"]] = relationship(cascade="all, delete-orphan", order_by="RubricCriterion.id")


class RubricCriterion(Base):
    __tablename__ = "rubric_criteria"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    description: Mapped[str] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float)


class Submission(Base):
    """One student's paper (one uploaded file)."""
    __tablename__ = "submissions"
    __table_args__ = (UniqueConstraint("exam_id", "upload_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(200))  # student ID / paper name
    filename: Mapped[str] = mapped_column(String(300))
    file_path: Mapped[str] = mapped_column(String(500))  # original, never modified; relative to DATA_DIR
    upload_key: Mapped[str] = mapped_column(String(64))  # sha256 of file bytes: re-upload is a no-op
    stage: Mapped[str] = mapped_column(String(30), default="uploaded")
    job_state: Mapped[str] = mapped_column(String(20), default="queued")
    message: Mapped[str] = mapped_column(Text, default="")  # plain-language status / failure reason
    ignore_quality: Mapped[bool] = mapped_column(Boolean, default=False)  # instructor override
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    pages: Mapped[list["Page"]] = relationship(cascade="all, delete-orphan", order_by="Page.number")
    answers: Mapped[list["Answer"]] = relationship(cascade="all, delete-orphan")


class Page(Base):
    __tablename__ = "pages"
    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)  # 1-based
    image_path: Mapped[str] = mapped_column(String(500))  # rendered page PNG, relative to DATA_DIR
    warnings: Mapped[list] = mapped_column(JSON, default=list)  # [{"code","message"}]
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)


class Answer(Base):
    """A region of the paper assigned to one question, with its OCR text and provisional score."""
    __tablename__ = "answers"
    __table_args__ = (UniqueConstraint("submission_id", "question_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    # [{"page": 1, "x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}] fractions of the page, instructor assigned
    regions: Mapped[list] = mapped_column(JSON, default=list)
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # raw machine output, never overwritten by edits
    edited_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # instructor draft
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    ocr_model: Mapped[str] = mapped_column(String(100), default="")
    # [{"page": 1, "ocr": "...", "edited": null, "confidence": 0.9}]; ocr_text/edited_text are these joined
    page_texts: Mapped[list | None] = mapped_column(JSON, default=list)
    history: Mapped[list["ScoreRecord"]] = relationship(cascade="all, delete-orphan", order_by="ScoreRecord.id")
    # pending | ready | stale | no_text | unavailable
    score_status: Mapped[str] = mapped_column(String(20), default="pending")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    score_message: Mapped[str] = mapped_column(Text, default="")
    score_inputs_hash: Mapped[str] = mapped_column(String(64), default="")
    score_model: Mapped[str] = mapped_column(String(100), default="")


class ScoreRecord(Base):
    """Every recommendation ever computed, with fingerprints of the inputs it was based on. Never updated."""
    __tablename__ = "score_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    answer_id: Mapped[int] = mapped_column(ForeignKey("answers.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    score: Mapped[float] = mapped_column(Float)
    max_mark: Mapped[float] = mapped_column(Float)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    text_hash: Mapped[str] = mapped_column(String(64))
    setup_hash: Mapped[str] = mapped_column(String(64))  # question, model answer and rubric
    model: Mapped[str] = mapped_column(String(100))
