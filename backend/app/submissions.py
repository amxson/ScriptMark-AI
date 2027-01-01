"""US-06 to US-10: batch upload, processing status, review and provisional scores."""
import hashlib
import io
import os
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import db as database
from .auth import current_user
from .db import get_db
from .exams import owned_exam
from .models import Answer, Exam, Page, Question, Submission, User, audit, now
from .pipeline import quality, scoring, worker

MAX_BATCH = 50


@asynccontextmanager
async def _lifespan(_app):
    if os.environ.get("SCRIPTMARK_WORKER") != "0":
        worker.start()
    yield


router = APIRouter(prefix="/api", lifespan=_lifespan)


def owned_submission(submission_id: uuid.UUID, user: User, db: Session) -> Submission:
    sub = db.get(Submission, submission_id)
    exam = db.get(Exam, sub.exam_id) if sub else None
    if not exam or exam.deleted_at or exam.owner_id != user.id:
        raise HTTPException(404, "Submission not found.")
    return sub


def owned_answer(answer_id: uuid.UUID, user: User, db: Session) -> Answer:
    answer = db.get(Answer, answer_id)
    if not answer:
        raise HTTPException(404, "Answer not found.")
    owned_submission(answer.submission_id, user, db)
    return answer


def history_json(a: Answer, q: Question):
    """Newest first. A record is current only if it is the latest and still matches every input."""
    text = a.edited_text if a.edited_text is not None else a.ocr_text
    now_text, now_setup = scoring.text_hash(text or ""), scoring.setup_hash(q)
    out = []
    for position, r in enumerate(reversed(a.history)):
        changed = [label for label, old, new in (("answer text", r.text_hash, now_text),
                                                 ("marking setup", r.setup_hash, now_setup)) if old != new]
        out.append({"id": r.id, "created_at": r.created_at.isoformat() + "Z", "score": r.score,
                    "max_mark": r.max_mark, "model": r.model, "changed": changed,
                    "current": position == 0 and not changed and a.score_status == "ready"})
    return out


def answer_json(a: Answer, q: Question):
    return {
        "page_texts": a.page_texts, "history": history_json(a, q),
        "id": a.id, "question_id": a.question_id, "question_number": q.number, "prompt": q.prompt,
        "max_mark": q.max_mark, "regions": a.regions, "ocr_text": a.ocr_text, "edited_text": a.edited_text,
        "ocr_confidence": a.ocr_confidence, "ocr_model": a.ocr_model, "score_status": a.score_status,
        "score": a.score if a.score_status in ("ready", "stale") else None,
        "score_message": a.score_message, "score_model": a.score_model, "evidence": a.evidence or [],
    }


def submission_json(sub: Submission, exam: Exam):
    ready = [a for a in sub.answers if a.score_status == "ready"]
    return {
        "id": sub.id, "label": sub.label, "filename": sub.filename, "stage": sub.stage,
        "job_state": sub.job_state, "message": sub.message, "created_at": sub.created_at.isoformat() + "Z",
        "updated_at": sub.updated_at.isoformat() + "Z",
        "page_count": len(sub.pages),
        "warnings": [{"page": p.number, **w} for p in sub.pages for w in (p.warnings or [])],
        "needs_mapping": not sub.answers,
        "scores": {"ready": len(ready), "total": len(exam.questions),
                   "score": round(sum(a.score for a in ready), 2) if ready else None,
                   "max": round(sum(q.max_mark for q in exam.questions), 4)},
    }


def detail_json(sub: Submission, db: Session):
    db.refresh(sub)
    exam = db.get(Exam, sub.exam_id)
    ids = [i for (i,) in db.query(Submission.id).filter_by(exam_id=exam.id).order_by(Submission.created_at, Submission.id)]
    at = ids.index(sub.id)
    questions = {q.id: q for q in exam.questions}
    answers = sorted((a for a in sub.answers if a.question_id in questions),
                     key=lambda a: questions[a.question_id].number)
    return submission_json(sub, exam) | {
        "exam_id": exam.id,
        "pages": [{"id": p.id, "number": p.number, "warnings": p.warnings or []} for p in sub.pages],
        "answers": [answer_json(a, questions[a.question_id]) for a in answers],
        "previous_id": ids[at - 1] if at else None,
        "next_id": ids[at + 1] if at + 1 < len(ids) else None,
    }


def _write_files(exam_id: uuid.UUID, data: bytes, images) -> tuple[Path, str, list[Page]]:
    """Save the original and its page images in a new folder. Returns (folder, original path, pages)."""
    folder = PurePosixPath("uploads") / str(exam_id) / uuid.uuid4().hex
    target = database.DATA_DIR / folder
    target.mkdir(parents=True)
    try:
        original = folder / f"original.{quality.sniff(data)}"  # never use the client's name as a path
        (database.DATA_DIR / original).write_bytes(data)
        pages = []
        for number, image in enumerate(images, 1):
            path = folder / f"page{number}.png"
            image.save(database.DATA_DIR / path)
            pages.append(Page(number=number, image_path=str(path), warnings=[], metrics={}))
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target, str(original), pages


def _store(db: Session, exam: Exam, filename: str, data: bytes, key: str) -> Submission:
    images = quality.load_pages(data)
    target, original, pages = _write_files(exam.id, data, images)
    try:
        sub = Submission(exam_id=exam.id, label=Path(filename).stem[:200] or "paper", filename=filename[:300],
                         file_path=original, upload_key=key, pages=pages)
        sub.answers = worker.default_mapping(exam, [p.number for p in pages])
        db.add(sub)
        db.commit()
        return sub
    except Exception:
        db.rollback()
        shutil.rmtree(target, ignore_errors=True)
        raise


@router.post("/exams/{exam_id}/submissions")
def upload(exam_id: uuid.UUID, files: list[UploadFile] = File(...), user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    exam = owned_exam(exam_id, user, db)
    if len(files) > MAX_BATCH:
        raise HTTPException(400, f"Upload at most {MAX_BATCH} files at a time.")
    accepted, duplicates, rejected = [], [], []
    for f in files:
        name = Path((f.filename or "paper").replace("\\", "/")).name
        data = f.file.read(quality.MAX_FILE_BYTES + 1)
        key = hashlib.sha256(data).hexdigest()
        if db.query(Submission.id).filter_by(exam_id=exam_id, upload_key=key).first():
            duplicates.append({"filename": name})
            continue
        try:
            stored = _store(db, exam, name, data, key)
            accepted.append(stored)
            audit(db, user, "submission_paper", stored.id, "CREATE")
            db.commit()
        except quality.BadFile as exc:
            rejected.append({"filename": name, "reason": str(exc)})
        except IntegrityError:
            duplicates.append({"filename": name})
        except OSError:
            rejected.append({"filename": name, "reason": "The file could not be saved."})
    worker.wake()
    for sub in accepted:
        db.refresh(sub)
    return {"accepted": [submission_json(s, exam) for s in accepted], "duplicates": duplicates, "rejected": rejected}


@router.get("/exams/{exam_id}/submissions")
def list_submissions(exam_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    exam = owned_exam(exam_id, user, db)
    subs = db.query(Submission).filter_by(exam_id=exam_id).order_by(Submission.created_at, Submission.id).all()
    return {"items": [submission_json(s, exam) for s in subs], "counts": {
        "total": len(subs),
        "ready": sum(s.stage == "ready_for_review" and s.job_state == "idle" for s in subs),
        "processing": sum(s.job_state in ("queued", "running") for s in subs),
        "attention": sum(s.job_state in ("failed", "blocked") for s in subs),
    }}


@router.get("/submissions/{submission_id}")
def get_submission(submission_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sub = owned_submission(submission_id, user, db)
    # As in the design's sequence diagram: saved text is used if there is any; otherwise, once the quality
    # check has passed, opening the paper reads it there and then instead of waiting for its turn.
    if sub.stage == "quality_checked" and sub.job_state == "queued" and worker.claim_one(sub.id):
        worker.process(sub.id)
    return detail_json(sub, db)


@router.get("/pages/{page_id}/image")
def page_image(page_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    page = db.get(Page, page_id)
    if not page:
        raise HTTPException(404, "Page not found.")
    owned_submission(page.submission_id, user, db)
    path = database.DATA_DIR / page.image_path
    if not path.is_file():
        raise HTTPException(404, "Page image is missing.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


class Region(BaseModel):
    page: int = Field(ge=1)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


class MappedAnswer(BaseModel):
    question_id: uuid.UUID
    regions: list[Region] = Field(min_length=1, max_length=20)


class Mapping(BaseModel):
    answers: list[MappedAnswer] = Field(min_length=1)


def _idle_only(sub: Submission):
    if sub.job_state == "running":
        raise HTTPException(409, "This paper is being processed. Try again in a moment.")


def _queue(db: Session, sub: Submission):
    # Conditional update: the worker may have claimed this paper since it was checked.
    claimed = db.query(Submission).filter(Submission.id == sub.id, Submission.job_state != "running") \
        .update({"job_state": "queued", "message": "", "updated_at": now()}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(409, "This paper is being processed. Try again in a moment.")
    db.commit()
    db.refresh(sub)
    worker.wake()


@router.put("/submissions/{submission_id}/mapping")
def set_mapping(submission_id: uuid.UUID, body: Mapping, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sub = owned_submission(submission_id, user, db)
    _idle_only(sub)
    exam = db.get(Exam, sub.exam_id)
    question_ids = {q.id for q in exam.questions}
    pages = {p.number for p in sub.pages}
    if len({a.question_id for a in body.answers}) != len(body.answers):
        raise HTTPException(400, "Each question can be mapped only once.")
    existing = {a.question_id: a for a in sub.answers}
    sub.mapping_version += 1
    answers = []
    for item in body.answers:
        if item.question_id not in question_ids:
            raise HTTPException(400, "A mapped question does not belong to this exam.")
        regions = [r.model_dump() for r in item.regions]
        for r in regions:
            if r["page"] not in pages or r["x"] + r["w"] > 1.001 or r["y"] + r["h"] > 1.001:
                raise HTTPException(400, "A region is outside the paper.")
        answer = existing.get(item.question_id)
        if answer is None:
            answer = Answer(question_id=item.question_id, regions=regions)
        elif answer.regions != regions:
            # Text and score belonged to a different part of the page.
            answer.page_texts = []
            answer.score_status, answer.score_message = "pending", ""
            answer.regions = regions
        answers.append(answer)
    # Readings of questions that are no longer mapped stop being current.
    for question_id, answer in existing.items():
        if question_id not in {a.question_id for a in answers}:
            answer.page_texts = []
    sub.answers = answers
    audit(db, user, "submission_paper", sub.id, "UPDATE")
    if sub.stage != "uploaded":
        sub.stage = "quality_checked"
    _queue(db, sub)
    return detail_json(sub, db)


@router.post("/submissions/{submission_id}/retry")
def retry(submission_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sub = owned_submission(submission_id, user, db)
    _idle_only(sub)
    if sub.job_state == "idle" and sub.stage == "ready_for_review":
        if not any(a.score_status == "unavailable" for a in sub.answers):
            raise HTTPException(409, "There is no failed step to retry.")
        sub.stage = "ocr_extracted"
    _queue(db, sub)
    return submission_json(sub, db.get(Exam, sub.exam_id))


@router.post("/submissions/{submission_id}/replace")
def replace_scan(submission_id: uuid.UUID, file: UploadFile = File(...), user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Swap the scan of an existing paper, so a rescan never becomes a second submission."""
    sub = owned_submission(submission_id, user, db)
    _idle_only(sub)
    exam = db.get(Exam, sub.exam_id)
    name = Path((file.filename or "paper").replace("\\", "/")).name
    data = file.file.read(quality.MAX_FILE_BYTES + 1)
    key = hashlib.sha256(data).hexdigest()
    if key == sub.upload_key:
        raise HTTPException(409, "This is the same file as the current scan. Choose the new scan.")
    if db.query(Submission.id).filter_by(exam_id=exam.id, upload_key=key).first():
        raise HTTPException(409, "This file is already uploaded as another paper in this exam.")
    try:
        target, original, pages = _write_files(exam.id, data, quality.load_pages(data))
    except quality.BadFile as exc:
        raise HTTPException(400, str(exc))
    except OSError:
        raise HTTPException(500, "The file could not be saved.")
    old_folder = (database.DATA_DIR / sub.file_path).parent
    try:
        # Takes the write lock first, so the worker cannot claim the paper half way through.
        claimed = db.query(Submission).filter(Submission.id == sub.id, Submission.job_state != "running") \
            .update({"job_state": "queued", "updated_at": now()}, synchronize_session=False)
        if not claimed:
            raise HTTPException(409, "This paper is being processed. Try again in a moment.")
        sub.answers, sub.recommendations = [], []
        sub.source_version += 1
        audit(db, user, "submission_paper", sub.id, "UPDATE")
        db.flush()  # old answers must be gone before new ones use the same questions
        sub.pages = pages
        sub.answers = worker.default_mapping(exam, [p.number for p in pages])
        sub.filename, sub.file_path, sub.upload_key = name[:300], original, key
        sub.stage, sub.job_state, sub.message = "uploaded", "queued", ""
        sub.ignore_quality, sub.attempts = False, 0
        db.commit()
    except Exception as exc:
        db.rollback()
        shutil.rmtree(target, ignore_errors=True)
        if isinstance(exc, IntegrityError):
            raise HTTPException(409, "This file is already uploaded as another paper in this exam.")
        raise
    shutil.rmtree(old_folder, ignore_errors=True)
    worker.wake()
    db.refresh(sub)
    return submission_json(sub, exam)


@router.post("/submissions/{submission_id}/process-anyway")
def process_anyway(submission_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sub = owned_submission(submission_id, user, db)
    _idle_only(sub)
    if not any(p.warnings for p in sub.pages):
        raise HTTPException(409, "This paper has no quality warnings to override.")
    sub.ignore_quality = True
    audit(db, user, "submission_paper", sub.id, "UPDATE")
    if sub.job_state == "blocked":
        _queue(db, sub)
    else:
        db.commit()
    return submission_json(sub, db.get(Exam, sub.exam_id))


@router.delete("/submissions/{submission_id}")
def delete_submission(submission_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sub = owned_submission(submission_id, user, db)
    _idle_only(sub)
    folder = (database.DATA_DIR / sub.file_path).parent
    audit(db, user, "submission_paper", sub.id, "DELETE")
    db.delete(sub)
    db.commit()
    shutil.rmtree(folder, ignore_errors=True)
    return {"ok": True}


class TextIn(BaseModel):
    text: str = Field(max_length=20000)
    page: int | None = None  # required when the answer spans several pages


@router.put("/answers/{answer_id}/text")
def save_text(answer_id: uuid.UUID, body: TextIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    answer = owned_answer(answer_id, user, db)
    _idle_only(db.get(Submission, answer.submission_id))
    pages = [dict(p) for p in answer.page_texts]
    if body.page is None and len(pages) > 1:
        raise HTTPException(400, "Say which page this text belongs to.")
    if pages:
        entry = next((p for p in pages if body.page in (None, p["page"])), None)
        if not entry:
            raise HTTPException(400, "This question has no text on that page.")
        entry["edited"] = body.text
        answer.page_texts = pages
    else:  # typed by hand where nothing was read
        answer.page_texts = [{"page": min(r["page"] for r in answer.regions), "ocr": "", "edited": body.text}]
    answer.mark_stale("The text was edited. Rescore to update the recommendation.")
    audit(db, user, "answer", answer.id, "REVIEW")
    db.commit()
    return answer_json(answer, db.get(Question, answer.question_id))


@router.post("/answers/{answer_id}/rescore")
def rescore(answer_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    answer = owned_answer(answer_id, user, db)
    sub = db.get(Submission, answer.submission_id)
    _idle_only(sub)
    if answer.ocr_text is None and answer.edited_text is None:
        raise HTTPException(409, "Text has not been extracted yet.")
    worker.apply_score(db, answer)
    audit(db, user, "answer", answer.id, "REVIEW")
    db.commit()
    return answer_json(answer, db.get(Question, answer.question_id))
