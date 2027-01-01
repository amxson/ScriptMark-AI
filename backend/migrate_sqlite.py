"""Copy the earlier SQLite database (data/scriptmark.db) into PostgreSQL. The SQLite file is only read.

    python migrate_sqlite.py [path/to/scriptmark.db]

Scans are not moved: both versions use the same data/uploads folder. Refuses to write into a used database.
"""
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from app.db import DATA_DIR, SessionLocal, init_db
from app.models import (Answer, Exam, ModelAnswer, OcrResult, Page, Question, RubricCriterion, ScoreRecommendation,
                        Submission, User)


def when(value):
    return datetime.fromisoformat(value) if value else None


def migrate(source: Path) -> Counter:
    old = sqlite3.connect(f"file:{source.resolve().as_posix()}?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    rows = lambda table: old.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
    init_db()
    done = Counter()
    with SessionLocal() as db:
        if db.query(Exam).first():
            raise SystemExit("The PostgreSQL database already has exams. Nothing was copied.")
        users = {u.email: u for u in db.query(User)}
        ids = {}
        for r in rows("users"):
            user = users.get(r["email"]) or User(email=r["email"])
            user.name, user.password_hash = r["name"], r["password_hash"]
            db.add(user)
            ids["u", r["id"]] = user
        db.flush()
        exams, questions, papers, pages, answers = {}, {}, {}, {}, {}
        for r in rows("exams"):
            exams[r["id"]] = Exam(owner_id=ids["u", r["owner_id"]].id, title=r["title"], course=r["course"],
                                  exam_date=r["exam_date"], deleted_at=when(r["deleted_at"]),
                                  created_at=when(r["created_at"]))
        criteria = rows("rubric_criteria")
        for r in rows("questions"):
            q = Question(number=r["number"], prompt=r["prompt"], max_mark=r["max_mark"], model_answer=r["model_answer"])
            q.criteria.extend(RubricCriterion(description=c["description"], weight=c["weight"])
                              for c in criteria if c["question_id"] == r["id"])
            exams[r["exam_id"]].questions.append(q)
            questions[r["id"]] = q
        db.add_all(exams.values())
        db.flush()
        for r in rows("submissions"):
            papers[r["id"]] = Submission(
                exam_id=exams[r["exam_id"]].id, label=r["label"], filename=r["filename"], file_path=r["file_path"],
                upload_key=r["upload_key"], stage=r["stage"], job_state=r["job_state"], message=r["message"],
                ignore_quality=bool(r["ignore_quality"]), attempts=r["attempts"],
                created_at=when(r["created_at"]), updated_at=when(r["updated_at"]))
        db.add_all(papers.values())
        for r in rows("pages"):
            metrics = json.loads(r["metrics"] or "{}")
            page = Page(number=r["number"], image_path=r["image_path"], warnings=json.loads(r["warnings"] or "[]"),
                        metrics=metrics, blur_score=metrics.get("blur"), skew_angle=metrics.get("skew"),
                        darkness_ratio=round(1 - metrics["brightness"] / 255, 4) if "brightness" in metrics else None)
            straight = (DATA_DIR / r["image_path"]).with_name(f"{Path(r['image_path']).stem}-straight.png")
            if straight.is_file():
                page.processed_path = straight.relative_to(DATA_DIR).as_posix()
            papers[r["submission_id"]].pages.append(page)
            pages[r["submission_id"], r["number"]] = page
        db.flush()
        for r in rows("answers"):
            paper = papers[r["submission_id"]]
            question = questions[r["question_id"]]
            answer = Answer(question_id=question.id, regions=json.loads(r["regions"]), score_status=r["score_status"],
                            score_message=r["score_message"], score_inputs_hash=r["score_inputs_hash"],
                            score_model=r["score_model"])
            paper.answers.append(answer)
            answers[r["id"]] = (paper, question)
            texts = json.loads(r["page_texts"] or "[]") if "page_texts" in r.keys() else []
            if not texts and r["ocr_text"] is not None:
                texts = [{"page": min(x["page"] for x in answer.regions), "ocr": r["ocr_text"],
                          "edited": r["edited_text"], "confidence": r["ocr_confidence"]}]
            for t in texts:
                pages[r["submission_id"], t["page"]].ocr_results.append(OcrResult(
                    question_id=question.id, raw_text=t["ocr"], edited_text=t.get("edited"),
                    confidence=t.get("confidence"), model_version=r["ocr_model"]))
        records = rows("score_records")
        latest = {r["answer_id"]: r["id"] for r in records}
        for r in records:
            paper, question = answers[r["answer_id"]]
            paper.recommendations.append(ScoreRecommendation(
                question_id=question.id, score=r["score"], max_mark=r["max_mark"], evidence=json.loads(r["evidence"]),
                text_hash=r["text_hash"], setup_hash=r["setup_hash"], model=r["model"],
                is_stale=r["id"] != latest[r["answer_id"]], created_at=when(r["created_at"])))
        db.commit()
        for name, items in (("users", ids), ("exams", exams), ("questions", questions), ("papers", papers),
                            ("pages", pages), ("answers", answers)):
            done[name] = len(items)
        done["model answers"] = db.query(ModelAnswer).count()
        done["recommendations"] = len(records)
    return done


if __name__ == "__main__":
    print(dict(migrate(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA_DIR / "scriptmark.db")))
