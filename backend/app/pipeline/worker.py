"""Persistent job queue: a job is a Submission row with job_state="queued"."""
import logging
import threading
import time
import uuid

from PIL import Image
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from .. import db as database
from ..models import Answer, Exam, ScoreRecommendation, Submission, now
from . import ocr, quality, scoring

log = logging.getLogger("scriptmark.worker")
_wake = threading.Event()
_thread = None
WHOLE_PAGE = {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}


def default_mapping(exam, page_numbers: list[int]) -> list[Answer]:
    qs = list(exam.questions)
    if len(qs) == 1:
        return [Answer(question_id=qs[0].id, regions=[{"page": p, **WHOLE_PAGE} for p in page_numbers])]
    if qs and len(qs) == len(page_numbers):
        return [Answer(question_id=q.id, regions=[{"page": p, **WHOLE_PAGE}]) for q, p in zip(qs, page_numbers)]
    return []


def apply_score(db, answer: Answer):
    from ..models import Question
    question = db.get(Question, answer.question_id)
    text = answer.edited_text if answer.edited_text is not None else answer.ocr_text
    try:
        result = scoring.score_answer(question, text or "")
    except Exception:
        log.exception("scoring failed for answer %s", answer.id)
        result = {"score_status": "unavailable", "score": None, "evidence": [],
                  "score_message": "Scoring failed. Try rescoring."}
    ready = result["score_status"] == "ready"
    used = scoring.inputs_hash(question, text or "") if ready else ""
    if ready:
        # The rubric may have been edited while the model was running.
        db.refresh(question)
        db.expire(question, ["criteria"])
        if scoring.inputs_hash(question, text or "") != used:
            result |= {"score_status": "stale",
                       "score_message": "The marking setup changed during scoring. Recalculate."}
    if result["score_status"] in ("ready", "stale") and result["score"] is not None:
        _remember(db, answer, question, text or "", result)
    for key, value in result.items():
        if key not in ("score", "evidence"):  # those are kept in score_recommendations
            setattr(answer, key, value)
    answer.score_inputs_hash = used
    answer.score_model = scoring.model_name() if ready else ""


def _page_image(page) -> Image.Image:
    with Image.open(database.DATA_DIR / page.image_path) as img:
        return img.convert("RGB")


def _remember(db, answer, question, text, result):
    """Keep the recommendation in the history, unless it repeats the latest one exactly."""
    record = ScoreRecommendation(question_id=question.id, score=result["score"], max_mark=question.max_mark,
                         evidence=result["evidence"], explanation=result.get("score_message", ""), is_stale=False,
                         text_hash=scoring.text_hash(text), setup_hash=scoring.setup_hash(question),
                         model=scoring.model_name())
    last = answer.history[-1] if answer.history else None
    if last and all(getattr(last, k) == getattr(record, k) for k in ("score", "text_hash", "setup_hash", "model")):
        last.is_stale = result["score_status"] != "ready"
        return
    for older in answer.history:
        older.is_stale = True
    record.is_stale = result["score_status"] != "ready"
    answer.paper.recommendations.append(record)


def _straightened(page):
    path = database.DATA_DIR / page.image_path
    return path.with_name(f"{path.stem}-straight.png")


def _ocr_image(page) -> Image.Image:
    straight = _straightened(page)
    if not straight.is_file():
        return _page_image(page)
    with Image.open(straight) as img:
        return img.convert("RGB")


def _prepare(page) -> Image.Image:
    """Clean the (straightened) page for recognition and keep that copy."""
    image = quality.clean(_ocr_image(page))
    path = database.DATA_DIR / page.image_path
    cleaned = path.with_name(f"{path.stem}-processed.png")
    image.save(cleaned)
    page.processed_path = cleaned.relative_to(database.DATA_DIR).as_posix()
    return image


def _quality(db, sub):
    found = []
    for page in sub.pages:
        # Quality is always judged on the untouched render, so a retry cannot clear a warning.
        warnings, metrics, image = quality.check_page(_page_image(page), upside_down=_safe_upside_down)
        if metrics["skew"]:
            image.save(_straightened(page))
            page.processed_path = _straightened(page).relative_to(database.DATA_DIR).as_posix()
        page.warnings, page.metrics = warnings, metrics
        page.blur_score, page.skew_angle = metrics["blur"], metrics["skew"]
        page.darkness_ratio = round(1 - metrics["brightness"] / 255, 4)
        found += [f"Page {page.number}: {w['message']}" for w in warnings]
    if found and not sub.ignore_quality:
        sub.job_state, sub.message = "blocked", "Check the page quality warnings."
        return False
    sub.stage, sub.message = "quality_checked", ""
    return True


def _safe_upside_down(img):
    try:
        return ocr.looks_upside_down(img)
    except Exception:
        log.exception("orientation check skipped")
        return False


def _extract(db, sub):
    if not sub.answers:
        sub.answers = default_mapping(db.get(Exam, sub.exam_id), [p.number for p in sub.pages])
    if not sub.answers:
        sub.job_state, sub.message = "blocked", "Assign each question to a page or region to continue."
        return False
    images = {p.number: _prepare(p) for p in sub.pages}
    for answer in sub.answers:
        if answer.ocr_text is not None:
            continue  # unchanged region: keep its text and the instructor's corrections
        pages = []
        for number in sorted({r["page"] for r in answer.regions}):
            regions = [ocr.crop_region(images[number], r) for r in answer.regions if r["page"] == number]
            text, confidence = ocr.recognise(regions)
            pages.append({"page": number, "ocr": text, "edited": None, "confidence": confidence, "model": ocr.model_name()})
        answer.page_texts = pages
        answer.score_status, answer.score_message = "pending", ""
    sub.stage = "ocr_extracted"
    return True


def _score(db, sub):
    db.flush()
    for answer in sub.answers:
        apply_score(db, answer)
    sub.stage = "ready_for_review"
    return True


STEPS = {
    "uploaded": (_quality, "Quality check failed. Retry, or re-upload the paper."),
    "quality_checked": (_extract, "Handwriting recognition failed. Retry to run it again."),
    "ocr_extracted": (_score, "Scoring failed. Retry to run it again."),
}


def process(submission_id: uuid.UUID):
    """Run a claimed job from its last good stage, committing after each step."""
    with database.SessionLocal() as db:
        sub = db.get(Submission, submission_id)
        while sub and sub.stage in STEPS:
            step, failure = STEPS[sub.stage]
            try:
                attempts = sub.attempts
                proceed = step(db, sub)
                sub.updated_at = now()
                db.commit()
            except Exception as error:
                db.rollback()  # first: a failed flush leaves the session unusable until rolled back
                log.exception("submission %s failed", submission_id)
                sub = db.get(Submission, submission_id)
                if sub:
                    if isinstance(error, (StaleDataError, IntegrityError)) and attempts < 3:
                        sub.job_state = "queued"  # a question was removed mid-run: redo with what remains
                    else:
                        if isinstance(error, ocr.OcrTimeout):
                            failure = "Handwriting recognition timed out. Retry to run it again."
                        sub.job_state, sub.message = "failed", failure
                    db.commit()
                return
            if not proceed:
                return
        if sub:
            sub.job_state, sub.message = "idle", ""
            db.commit()


def claim() -> uuid.UUID | None:
    with database.SessionLocal() as db:
        row = db.query(Submission.id).join(Exam, Exam.id == Submission.exam_id) \
            .filter(Submission.job_state == "queued", Exam.deleted_at.is_(None)) \
            .order_by(Submission.updated_at, Submission.id).first()
        if not row:
            return None
        res = db.execute(update(Submission).where(Submission.id == row[0], Submission.job_state == "queued")
                         .values(job_state="running", attempts=Submission.attempts + 1))
        db.commit()
        return row[0] if res.rowcount == 1 else None


def claim_one(submission_id: uuid.UUID) -> bool:
    """Take this particular queued paper, unless the background worker already has it."""
    with database.SessionLocal() as db:
        res = db.execute(update(Submission).where(Submission.id == submission_id, Submission.job_state == "queued")
                         .values(job_state="running", attempts=Submission.attempts + 1))
        db.commit()
        return res.rowcount == 1


def reset_interrupted():
    with database.SessionLocal() as db:
        db.query(Submission).filter_by(job_state="running").update({"job_state": "queued"})
        db.commit()


def run_pending():
    while (job := claim()) is not None:
        process(job)


def _loop():
    while True:
        try:
            run_pending()
        except Exception:
            log.exception("worker loop error")
            time.sleep(5)
            try:
                reset_interrupted()  # single worker: nothing else can own a "running" row
            except Exception:
                log.exception("could not requeue interrupted jobs")
        _wake.wait(2)
        _wake.clear()


def wake():
    _wake.set()


def start():
    global _thread
    if _thread and _thread.is_alive():
        return
    reset_interrupted()
    _thread = threading.Thread(target=_loop, name="scriptmark-worker", daemon=True)
    _thread.start()


if __name__ == "__main__":
    database.init_db()
    reset_interrupted()
    _loop()
