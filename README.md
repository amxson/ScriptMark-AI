# ScriptMark AI (Sprint 1)

AI-assisted marking of English handwritten short answers. Recommendations are **provisional**; the instructor decides every mark.

## Features (Sprint 1)

| Story | Feature |
|---|---|
| US-01 | Instructor sign-in; each instructor sees only their own exams |
| US-02 | Create, edit and delete exams with typed confirmation |
| US-03 | Questions with marks; exam total calculated automatically |
| US-04 | Model answers |
| US-05 | Weighted rubric with mismatch warning |
| US-06 | Batch upload of PDF, JPG and PNG papers |
| US-07 | Blur, darkness and orientation warnings |
| US-08 | Scan beside editable handwriting transcription, page by page |
| US-09 | Provisional AI score with evidence per criterion and history |
| US-10 | Progress dashboard with retry |

## Architecture

```mermaid
flowchart LR
    B[React and TypeScript] -->|session cookie| A[FastAPI]
    A --> D[(PostgreSQL 16)]
    A --> F[File storage]
    W[Background worker] --> D
    W --> F
    W --> C[OpenCV checks]
    W --> O[TrOCR handwriting model]
    W --> S[Entailment scoring]
```

## Install and run

Needs Windows, Python 3.13 and Node 20+ on the PATH, about 4 GB of free memory, 7 GB of disk and an internet connection for the first start.

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The first start installs packages, builds the interface and installs PostgreSQL 16 into the project folder and downloads the models (about 2.3 GB besides the packages), then serves http://127.0.0.1:8000. The demo password is printed in the window and saved in `demo.env`. Later starts work offline.

Options: `-Port 8080`, `-Https` (TLS 1.3 with a self-signed certificate, so the browser warns once) and `-SentenceBert` (score with the design's Sentence-BERT model instead of the more accurate default).

PostgreSQL listens on 127.0.0.1:5433 only; its files are in `pgdata/` and its generated password in `db.env`, neither of which is committed. To bring an older SQLite copy across: `cd backend; ..\.venv\Scripts\python.exe migrate_sqlite.py`.

## Accounts

`demo@scriptmark.test` and `other@scriptmark.test` (to show that exams are private). `start.ps1` creates them, prints their shared password and saves it in `demo.env`. No password is stored in this repository.

## Load the demonstration papers

Once, after the first start: stop the server (Ctrl+C), then

```powershell
cd backend; ..\.venv\Scripts\python.exe prepare_demo.py; cd ..
```

This processes three three-question papers (A, B, C) into the demo exam. It takes a few minutes. Then run `start.ps1` again.

## Sample papers

`samples/papers/` (regenerate with `python samples/make_samples.py`). They are **synthetic**: typed with handwriting-style fonts, not written by students.

| File | Shows |
|---|---|
| student-001_q1.png | full answer |
| student-002_q1.jpg | paraphrased, partly complete answer |
| student-003_q1.png | wrong answer |
| student-004_blurry.png | blur warning |
| student-005_dark.png | darkness warning |
| student-006_upside-down.png | orientation warning |
| student-007_two-pages.pdf | two questions, one per page |

## Presentation

`docs/DEMO_GUIDE.md` is a timed script with what to click and say, likely questions and how to test real handwriting. `docs/DESIGN_ALIGNMENT.md` compares the application with the design document.

## Checks

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest -q
```

Browser workflow (server running, Microsoft Edge installed, `pip install playwright`):

```powershell
.\.venv\Scripts\python.exe e2e\run_demo_flow.py
.\.venv\Scripts\python.exe e2e\verify_status.py
```

## How it works

| Part | Choice |
|---|---|
| UI | React, TypeScript, Vite (served by the backend) |
| API | FastAPI, SQLAlchemy, PostgreSQL 16 |
| Jobs | each paper row is a persistent job; one background worker thread |
| Images | OpenCV quality checks; pypdfium2 for PDF |
| Recognition | OpenCV line splitting, then TrOCR handwritten (base if downloaded, else small); Windows OCR only if neither is |
| Scoring | entailment model per rubric criterion (see `docs/SCORING.md`); similarity fallback |

The viewer shows which recogniser and scoring method produced each result. `CONTRACT.md` describes the API.

## Known limitations

- **Scoring is a first draft.** On a fresh self-written test set its average error was 1.00 mark per answer (similarity baseline 1.90); keyword lists still fool it. See `docs/SCORING.md`.

- **Not tested on real handwriting.** All samples are font-rendered. `evaluation/ocr_check.py` gives 0% CER on three of them, which only shows the pipeline works.
- On this laptop (CPU) reading a page of 3 to 6 lines took 9.5 s typically and 11.9 s at worst, so the 10 s per page target (NFR-02) is not reliably met.
- Question mapping is by page or instructor-drawn band; there is no automatic layout detection.
- One upload file is one paper. Several photos of one student's paper must be combined into a PDF.
- Orientation checks are heuristics.
- No approval step, audit screen or export (Sprint 2 and 3).
- Runs on this computer only. HTTPS is optional and self-signed; deployment needs a real certificate.
- Accounts are created by `seed.py`; no registration or admin role.
- Deleting an exam hides it and keeps its files; deleting one paper removes its files.
