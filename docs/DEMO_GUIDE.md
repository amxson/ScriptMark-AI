# Demonstration and defence guide

Start with `start.ps1`, open http://127.0.0.1:8000, sign in as `demo@scriptmark.test` (password in `demo.env`).
Load the demonstration papers first (see the README). **Ten minutes before:** upload any one paper and delete it, so the models are already loaded.
The order to present in is the 12-step table in `../README.md`.

## The system in one breath

React UI → FastAPI → SQLite and local files. Uploading only saves the paper and queues it. A background worker checks image quality (OpenCV), splits pages into lines, reads them with TrOCR, and suggests marks per rubric criterion with an entailment model. The UI polls for status. Nothing is ever final: there is no approval in Sprint 1.

## The ten stories

| Story | Where to show it | Code |
|---|---|---|
| US-01 Sign in, ownership | Login page; second account sees no exams | `backend/app/auth.py`, `owned_exam` in `exams.py` |
| US-02 Exams | Exams page: New, Edit, Delete (type the title) | `exams.py`, `pages/ExamList.tsx` |
| US-03 Questions and total | Exam → Questions and rubrics; total at top | `exam_json` in `exams.py` |
| US-04 Model answer | Same screen, Model answer box | `Question.model_answer` in `models.py` |
| US-05 Rubric validation | Make weights 4, 3, 2 on a 10-mark question | `question_problems` in `exams.py` |
| US-06 Batch upload | Upload papers: `samples/demo` D, E, F | `upload` in `submissions.py` |
| US-07 Quality checks | Warnings on the dashboard after that upload | `pipeline/quality.py` |
| US-08 Scan and text | Open review on B-partial; turn pages | `pipeline/ocr.py`, `pages/Review.tsx` |
| US-09 Provisional score | Panel under the text; Recommendation history | `pipeline/scoring.py`, `ScoreRecord` |
| US-10 Progress | Dashboard cards, Stage and State columns, Retry | `pipeline/worker.py`, `pages/Dashboard.tsx` |

## Likely questions

**Why are passwords safe?** Argon2 hashes. The session is a random token in an HttpOnly, SameSite=Strict cookie; only its hash is stored. Five wrong passwords lock the account for 15 minutes.

**Can one teacher see another's papers by changing the number in the address?** No. Every exam, question, paper, page image and answer is checked against the signed-in owner and answers "not found". Tests cover each endpoint.

**Why is the total never wrong?** It is not stored. It is added up from the questions each time.

**What happens if the computer stops during processing?** Each paper is a job row in the database. On restart, "running" jobs go back to "queued" and continue from the last completed stage. `e2e/verify_status.py` demonstrates this.

**What if OCR fails?** The paper keeps its last good stage, shows Failed, and can be retried. A failure is never shown as a score of zero.

**Why not Redis and Celery?** One machine and one worker. A database queue is enough, survives restarts and is easy to explain. It would not scale to several workers without changes.

**Which OCR model and why?** Microsoft TrOCR, pretrained on the IAM handwriting set, run locally so student work never leaves the machine. It reads one line at a time, so OpenCV splits the page into lines first. We did not train it.

**How accurate is it?** We have not measured it on real student handwriting or on IAM. On our font-rendered samples it reads without errors, which only shows the pipeline works.

**How is the mark calculated?** For each rubric criterion an entailment model checks whether a sentence of the answer states it. Awarded weights are added, never above the question maximum.

**Is the score reliable?** Not enough to use unchecked. Average error 1.00 mark per answer on a small self-written test set, down from 1.90 with sentence similarity. Explain `SCORING.md`: how it was measured and what still fails.

**Why did you change the method?** Similarity gave correct paraphrases zero. We compared alternatives by MAE, chose on development answers and tested once on unseen ones.

**Which question does each page belong to?** If the page count equals the question count, page i is question i. Otherwise the instructor assigns pages or bands (Map questions). There is no automatic layout detection.

**Can a student game it?** Yes: a list of keywords is often rewarded. The app warns about such text, shows the sentence it relied on and leaves the decision to the instructor.

**What is left for Sprint 2?** Better semantic scoring, rescoring after correction without a button, mark adjustment, approval, and an audit log.
