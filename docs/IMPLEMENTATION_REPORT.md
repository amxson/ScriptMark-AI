# ScriptMark AI: Sprint 1 implementation report

**Group:** Abrhame Habtom, Amar Asfaw, Ammar Sedik, Daniel Birhanu. Department of Computer Science, Addis Ababa University.

## Summary

All ten Sprint 1 user stories are implemented as a web application that runs on one Windows computer. An instructor sets up an exam, uploads scanned answers, reads each scan beside its machine transcription, and sees a provisional mark with evidence. Marks are recommendations only; approval belongs to Sprint 2.

**Technology:** React, TypeScript and Vite; FastAPI; PostgreSQL 16 with SQLAlchemy; OpenCV; pypdfium2; TrOCR handwritten (pretrained); DeBERTa entailment model for scoring with a MiniLM similarity fallback; a database-backed job worker.

## User stories

| Story | Implemented | How it was verified | Result |
|---|---|---|---|
| US-01 Sign-in and ownership | Argon2 passwords, server-side sessions, lockout; every record checked against its owner | API tests; browser: wrong password, second instructor sees nothing | Pass |
| US-02 Exams | Create, edit, delete with typed confirmation | API tests; browser: create, edit, delete | Pass |
| US-03 Questions and totals | Unique numbers, positive marks, derived total | API tests; browser: add and remove a question | Pass |
| US-04 Model answers | One editable model answer per question | API tests; browser: edit and reload | Pass |
| US-05 Weighted rubric | Criteria with mismatch warning; exam ready only when all match | API tests; browser: 9 of 10 warning, then ready | Pass |
| US-06 Batch upload | Drag and drop of PDF, JPG, PNG with per-file result; content checks; duplicates rejected | API tests; browser: images and PDFs | Pass |
| US-07 Quality checks | Blur, darkness, blank, orientation and tilt warnings; instructor override; replacing a flagged scan without a second paper | Browser with synthetic bad pages | Pass on synthetic pages |
| US-08 Scan and transcription | Side by side, zoom, per-page text, editable draft, raw text kept | Browser: page switching, edit and save | Pass on synthetic pages |
| US-09 Provisional score | Mark per criterion with evidence; history with outdated entries identified | API tests; browser; separate accuracy test below | Works; accuracy limited |
| US-10 Progress dashboard | Queued, processing, warning, failed, ready; retry | Browser, including forced failure and server restart | Pass |

## Test results

| Check | Result |
|---|---|
| Automated tests (`backend/tests`), on PostgreSQL | 44 passed |
| Browser workflow (`e2e/run_demo_flow.py`), real OCR and scoring | 26 of 26 checks passed, no console errors or server tracebacks |
| Status, restart, failure and retry (`e2e/verify_status.py`) | 8 of 8 checks passed |

## Design alignment

The application follows the submitted design's screens and entity model; `DESIGN_ALIGNMENT.md` lists what still differs.

| Non-functional target | Result on the demonstration laptop |
|---|---|
| OCR under 10 s per page | 9.5 s typical, 11.9 s worst, on pages of 3 to 6 lines: not reliably met |
| Scoring under 5 s per answer | 1.2 s typical: met |
| HTTPS with TLS 1.3 | Available locally with a self-signed certificate (tested); not deployed |
| Audit log | Recorded; no screen yet |
| CER and WER on IAM | Not measured |

## Scoring accuracy

Fresh test of 30 answers (72 rubric verdicts), written and labelled by the development assistant: indicative only.

| Method | Mean absolute error (marks) | Verdicts correct | Wrongly awarded |
|---|---|---|---|
| Sentence similarity | 1.90 | 48/72 | 10 |
| Entailment (used) | 1.00 | 59/72 | 7 |

Details are in `SCORING.md`.

## Known limitations

**Handwriting recognition**
- **Not tested on real student handwriting.** All test pages are rendered with handwriting-style fonts. No character or word error rate is claimed for real scripts or for the IAM dataset.
- The recognition model is TrOCR base, a 1.4 GB download on first start.

**Scoring**
- Lists of keywords are often rewarded. The app warns but does not change the mark.
- Some correct paraphrases are under-marked and some wrong statements earn marks.
- The test set is small and was not marked by instructors.
- Every mark must be checked by the instructor.

**Other**
- Question mapping is by page or by areas the instructor selects; no automatic layout detection.
- One uploaded file is one student's paper.
- The "approved" status, mark adjustment, audit screen and export are not in Sprint 1.
- Runs locally; not deployed. Tested on Windows with Microsoft Edge only.
- Processing is slow on a laptop processor: expect a few minutes for a batch of three three-page papers.

## Screenshots

| Screen | File |
|---|---|
| Sign in | `screenshots/01-sign-in.png` |
| Exams | `screenshots/02-exams.png` |
| Questions and rubric | `screenshots/03-question-setup.png` |
| Rubric mismatch warning | `screenshots/04-rubric-warning.png` |
| Batch upload | `screenshots/05-upload.png` |
| Dashboard with quality warnings | `screenshots/06-quality-warnings.png` |
| Dashboard with scores | `screenshots/07-dashboard.png` |
| Scan, transcription and score | `screenshots/08-review.png` |
| Question mapping | `screenshots/09-mapping.png` |
