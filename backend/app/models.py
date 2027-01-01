"""Relational model, following the design document's ERD (Figure 4.8) and class diagram (Figure 4.4).

The ten designed tables: users, exams, questions, model_answers, rubric_criteria, submission_papers,
page_images, ocr_results, score_recommendations, audit_logs. Two support tables: sessions (sign-in) and
answer_mappings (which part of which page answers each question, and that answer's scoring state).
Column names follow the ERD; some Python attribute names are shorter.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, event
from sqlalchemy.ext.orderinglist import ordering_list
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .db import Base

# Submission lifecycle (last successful step). Failures are recorded separately in job_state.
STAGES = ("uploaded", "quality_checked", "ocr_extracted", "ready_for_review")
JOB_STATES = ("queued", "running", "idle", "failed", "blocked")
# How the four stages are written in the database.
STAGE_NAMES = dict(zip(STAGES, ("Uploaded", "QualityChecked", "OCRExtracted", "ReadyForReview")))


class Stage(TypeDecorator):
    impl = String(30)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return STAGE_NAMES.get(value, value)

    def process_result_value(self, value, dialect):
        return next((k for k, v in STAGE_NAMES.items() if v == value), value)


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def pk():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def fk(target: str, name: str | None = None, **kwargs):
    args = ([name] if name else []) + [ForeignKey(target, ondelete="CASCADE")]
    return mapped_column(*args, **kwargs)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('Instructor', 'Admin')"),)
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column("full_name", String(200))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="Instructor")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuthSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id")
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (CheckConstraint("action IN ('CREATE', 'UPDATE', 'DELETE', 'REVIEW')"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID] = mapped_column()  # no foreign key: the record outlives what it describes
    action: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


def audit(db: Session, user: User, entity_type: str, entity_id: uuid.UUID, action: str):
    db.add(AuditLog(user_id=user.id, entity_type=entity_type, entity_id=entity_id, action=action))


class Exam(Base):
    __tablename__ = "exams"
    __table_args__ = (CheckConstraint("status IN ('Draft', 'Ready')"), CheckConstraint("total_mark >= 0"))
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = mapped_column("instructor_id", ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    course: Mapped[str] = mapped_column("course_name", String(200))
    exam_date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    status: Mapped[str] = mapped_column(String(10), default="Draft")
    total_mark: Mapped[float] = mapped_column(Float, default=0)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    questions: Mapped[list["Question"]] = relationship(back_populates="exam", cascade="all, delete-orphan",
                                                       order_by="Question.number")


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (UniqueConstraint("exam_id", "question_number"), CheckConstraint("question_number > 0"),
                      CheckConstraint("maximum_mark > 0"))
    id: Mapped[uuid.UUID] = pk()
    exam_id: Mapped[uuid.UUID] = fk("exams.id")
    number: Mapped[int] = mapped_column("question_number", Integer)
    prompt: Mapped[str] = mapped_column("prompt_text", Text)
    max_mark: Mapped[float] = mapped_column("maximum_mark", Float)
    exam: Mapped[Exam] = relationship(back_populates="questions")
    reference: Mapped["ModelAnswer | None"] = relationship(cascade="all, delete-orphan", single_parent=True)
    criteria: Mapped[list["RubricCriterion"]] = relationship(cascade="all, delete-orphan",
                                                             order_by="RubricCriterion.position",
                                                             collection_class=ordering_list("position"))

    @property
    def model_answer(self) -> str:
        return self.reference.reference_text if self.reference else ""

    @model_answer.setter
    def model_answer(self, text: str):
        if not text:
            self.reference = None
        elif self.reference is None:
            self.reference = ModelAnswer(reference_text=text)
        elif self.reference.reference_text != text:
            self.reference.reference_text = text
            self.reference.version += 1


class ModelAnswer(Base):
    __tablename__ = "model_answers"
    id: Mapped[uuid.UUID] = pk()
    question_id: Mapped[uuid.UUID] = fk("questions.id", unique=True)
    reference_text: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class RubricCriterion(Base):
    __tablename__ = "rubric_criteria"
    __table_args__ = (CheckConstraint("weight > 0"),)
    id: Mapped[uuid.UUID] = pk()
    question_id: Mapped[uuid.UUID] = fk("questions.id")
    description: Mapped[str] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float)
    version: Mapped[int] = mapped_column(Integer, default=1)
    position: Mapped[int] = mapped_column(Integer, default=0)


class Submission(Base):
    """One student's paper (one uploaded file)."""
    __tablename__ = "submission_papers"
    __table_args__ = (UniqueConstraint("exam_id", "upload_key"),)
    id: Mapped[uuid.UUID] = pk()
    exam_id: Mapped[uuid.UUID] = fk("exams.id", index=True)
    label: Mapped[str] = mapped_column("student_ref", String(200))
    filename: Mapped[str] = mapped_column(String(300))
    file_path: Mapped[str] = mapped_column(String(500))  # original, never modified; relative to DATA_DIR
    upload_key: Mapped[str] = mapped_column(String(64))  # sha256 of file bytes: re-upload is a no-op
    stage: Mapped[str] = mapped_column("status", Stage, default="uploaded")
    job_state: Mapped[str] = mapped_column(String(20), default="queued")
    source_version: Mapped[int] = mapped_column(Integer, default=1)  # goes up when the scan is replaced
    mapping_version: Mapped[int] = mapped_column(Integer, default=1)  # goes up when pages are remapped
    message: Mapped[str] = mapped_column("last_error", Text, default="")  # plain-language status / failure reason
    ignore_quality: Mapped[bool] = mapped_column(Boolean, default=False)  # instructor override
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    pages: Mapped[list["Page"]] = relationship(cascade="all, delete-orphan", order_by="Page.number")
    answers: Mapped[list["Answer"]] = relationship(back_populates="paper", cascade="all, delete-orphan")
    recommendations: Mapped[list["ScoreRecommendation"]] = relationship(
        cascade="all, delete-orphan", order_by="ScoreRecommendation.created_at")


class Page(Base):
    __tablename__ = "page_images"
    id: Mapped[uuid.UUID] = pk()
    submission_id: Mapped[uuid.UUID] = fk("submission_papers.id", "paper_id", index=True)
    number: Mapped[int] = mapped_column("page_number", Integer)  # 1-based
    image_path: Mapped[str] = mapped_column("original_path", String(500))  # page as rendered; relative to DATA_DIR
    processed_path: Mapped[str | None] = mapped_column(String(500), nullable=True)  # cleaned copy read by OCR
    blur_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    darkness_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    skew_angle: Mapped[float | None] = mapped_column(Float, nullable=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list)  # [{"code","message"}]
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    ocr_results: Mapped[list["OcrResult"]] = relationship(cascade="all, delete-orphan")


class OcrResult(Base):
    """The text of one question on one page. Earlier readings are kept with is_current false."""
    __tablename__ = "ocr_results"
    id: Mapped[uuid.UUID] = pk()
    page_id: Mapped[uuid.UUID] = fk("page_images.id", index=True)
    question_id: Mapped[uuid.UUID] = fk("questions.id", index=True)
    raw_text: Mapped[str] = mapped_column(Text, default="")  # machine output, never overwritten by edits
    edited_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # instructor draft
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_version: Mapped[str] = mapped_column(String(100), default="")
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    source_version: Mapped[int] = mapped_column(Integer, default=1)
    mapping_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ScoreRecommendation(Base):
    """Every recommendation computed, with fingerprints of the text and marking setup it used."""
    __tablename__ = "score_recommendations"
    __table_args__ = (CheckConstraint("recommended_score >= 0 AND recommended_score <= max_mark"),)
    id: Mapped[uuid.UUID] = pk()
    paper_id: Mapped[uuid.UUID] = fk("submission_papers.id", index=True)
    question_id: Mapped[uuid.UUID] = fk("questions.id", index=True)
    score: Mapped[float] = mapped_column("recommended_score", Float)
    max_mark: Mapped[float] = mapped_column(Float)
    explanation: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    text_hash: Mapped[str] = mapped_column("ocr_version", String(64))
    setup_hash: Mapped[str] = mapped_column("rubric_version", String(64))  # question, model answer and rubric
    model: Mapped[str] = mapped_column(String(100))
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Answer(Base):
    """A region of the paper assigned to one question, and the state of its provisional score."""
    __tablename__ = "answer_mappings"
    __table_args__ = (UniqueConstraint("paper_id", "question_id"),)
    id: Mapped[uuid.UUID] = pk()
    submission_id: Mapped[uuid.UUID] = fk("submission_papers.id", "paper_id")
    question_id: Mapped[uuid.UUID] = fk("questions.id")
    # [{"page": 1, "x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}] fractions of the page, instructor assigned
    regions: Mapped[list] = mapped_column(JSON, default=list)
    # pending | ready | stale | no_text | unavailable
    score_status: Mapped[str] = mapped_column(String(20), default="pending")
    score_message: Mapped[str] = mapped_column(Text, default="")
    score_inputs_hash: Mapped[str] = mapped_column(String(64), default="")
    score_model: Mapped[str] = mapped_column(String(100), default="")
    paper: Mapped[Submission] = relationship(back_populates="answers")

    # --- text, kept in ocr_results -------------------------------------------------------------
    def _rows(self):
        """(page, current OCR row) in page order."""
        return [(page, row) for page in self.paper.pages for row in page.ocr_results
                if row.question_id == self.question_id and row.is_current] if self.paper else []

    @property
    def page_texts(self) -> list[dict]:
        return [{"page": p.number, "ocr": r.raw_text, "edited": r.edited_text, "confidence": r.confidence}
                for p, r in self._rows()]

    @page_texts.setter
    def page_texts(self, entries: list[dict]):
        current = {p.number: r for p, r in self._rows()}
        pages = {p.number: p for p in self.paper.pages} if self.paper else {}
        for entry in entries:
            row = current.pop(entry["page"], None)
            if row is not None and row.raw_text == entry["ocr"]:
                row.edited_text = entry.get("edited")
                continue
            if row is not None:
                row.is_current = False
            pages[entry["page"]].ocr_results.append(OcrResult(
                question_id=self.question_id, raw_text=entry["ocr"], edited_text=entry.get("edited"),
                confidence=entry.get("confidence"), model_version=entry.get("model", ""),
                source_version=self.paper.source_version, mapping_version=self.paper.mapping_version))
        for row in current.values():
            row.is_current = False

    @property
    def ocr_text(self) -> str | None:
        rows = self._rows()
        return "\n".join(r.raw_text for _, r in rows if r.raw_text) if rows else None

    @property
    def edited_text(self) -> str | None:
        rows = self._rows()
        if all(r.edited_text is None for _, r in rows):
            return None
        parts = [r.raw_text if r.edited_text is None else r.edited_text for _, r in rows]
        return "\n".join(t for t in parts if t)

    @property
    def ocr_confidence(self) -> float | None:
        sure = [r for _, r in self._rows() if r.raw_text and r.confidence is not None]
        if not sure:
            return None
        return round(sum(r.confidence * len(r.raw_text) for r in sure) / sum(len(r.raw_text) for r in sure), 4)

    @property
    def ocr_model(self) -> str:
        return next((r.model_version for _, r in self._rows()), "")

    # --- scores, kept in score_recommendations -------------------------------------------------
    @property
    def history(self) -> list["ScoreRecommendation"]:
        return [r for r in self.paper.recommendations if r.question_id == self.question_id] if self.paper else []

    def _latest(self):
        records = self.history
        return records[-1] if records and self.score_status in ("ready", "stale") else None

    @property
    def score(self) -> float | None:
        record = self._latest()
        return record.score if record else None

    @property
    def evidence(self) -> list:
        record = self._latest()
        return record.evidence if record else []

    def mark_stale(self, message: str = ""):
        self.score_status = "stale"
        if message:
            self.score_message = message
        for record in self.history:
            record.is_stale = True


@event.listens_for(Session, "before_flush")
def _note_changed_exams(session, _context, _instances):
    for item in (*session.new, *session.dirty, *session.deleted):
        if isinstance(item, Question):
            session.info.setdefault("exams", set()).add(item.exam_id or item.exam)  # a new exam has no id yet
        elif isinstance(item, (ModelAnswer, RubricCriterion)) and item.question_id:
            question = session.identity_map.get(session.identity_key(Question, item.question_id))
            if question:
                session.info.setdefault("exams", set()).add(question.exam_id)


@event.listens_for(Session, "before_commit")
def _update_exam_totals(session):
    """exams.total_mark and exams.status are stored, as the ERD has them, and kept in step here."""
    session.flush()
    for found in session.info.pop("exams", set()) - {None}:
        exam = found if isinstance(found, Exam) else session.get(Exam, found)
        if not exam:
            continue
        session.expire(exam, ["questions"])
        exam.total_mark = round(sum(q.max_mark for q in exam.questions), 4)
        ready = exam.questions and all(
            q.model_answer.strip() and q.criteria
            and round(sum(c.weight for c in q.criteria), 4) == round(q.max_mark, 4) for q in exam.questions)
        exam.status = "Ready" if ready else "Draft"
