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
    A --> D[(SQLite)]
    A --> F[File storage]
    W[Background worker] --> D
    W --> F
    W --> C[OpenCV checks]
    W --> O[TrOCR handwriting model]
    W --> S[Entailment scoring]
```

## Install and run

Needs Windows, Python 3.13 and Node 20+ on the PATH, about 4 GB of free memory, 5 GB of disk and an internet connection for the first start.

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The first start installs packages, builds the interface and downloads the models (about 1.1 GB besides the packages), then serves http://127.0.0.1:8000. The demo password is printed in the window and saved in `demo.env`. Later starts work offline.

Optional, more accurate handwriting model (1.3 GB more, used automatically once present):

```powershell
.\.venv\Scripts\python.exe download_models.py microsoft/trocr-base-handwritten
```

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

## Demonstration walkthrough (about 7 minutes)

Before the demo: start the app and upload any one paper so the models are loaded. See "Load the demonstration papers" above.

| Step | Do | Shows |
|---|---|---|
| 1 | Enter a wrong password, then sign in | US-01 |
| 2 | **New exam** (title, course, date), then **Edit** its title | US-02 |
| 3 | Add a 10-mark question with model answer and criteria 4, 3, 2 | US-03, US-04 |
| 4 | Point at the mismatch warning, change 2 to 3, save | US-05 |
| 5 | Delete that exam by typing its title | US-02 |
| 6 | Open **Computing Fundamentals Exam (demo)**: A, B, C are processed | US-10 |
| 7 | **Upload papers**: `samples/demo` D, E and F together | US-06 |
| 8 | Watch the status cards; read the three warnings | US-07, US-10 |
| 9 | **Open review** on B-partial; turn pages (the question follows) | US-08 |
| 10 | Question 1 of B (a paraphrase) gets 3/10 although about 7 is deserved: show the evidence and say the instructor decides | US-09 |
| 11 | Edit the text, **Save draft**, **Recalculate**, open **Recommendation history** | US-08, US-09 |
| 12 | Sign in as `other@scriptmark.test`: no exams are visible | US-01 |

More: `docs/IMPLEMENTATION_REPORT.md` (stories, verification, screenshots), `docs/DEMO_GUIDE.md` and `docs/SCORING.md`.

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
| API | FastAPI, SQLAlchemy, SQLite |
| Jobs | each paper row is a persistent job; one background worker thread |
| Images | OpenCV quality checks; pypdfium2 for PDF |
| Recognition | OpenCV line splitting, then TrOCR handwritten (base if downloaded, else small); Windows OCR only if neither is |
| Scoring | entailment model per rubric criterion (see `docs/SCORING.md`); similarity fallback |

The viewer shows which recogniser and scoring method produced each result. `CONTRACT.md` describes the API.

## Known limitations

- **Scoring is a first draft.** On a fresh self-written test set its average error was 1.00 mark per answer (similarity baseline 1.90); keyword lists still fool it. See `docs/SCORING.md`.

- **Not tested on real handwriting.** All samples are font-rendered. `evaluation/ocr_check.py` gives 0% CER on three of them, which only shows the pipeline works.
- On this laptop (CPU) a two-page paper took 51 s including model loading, so the 10 s per page target (NFR-02) is not demonstrated.
- Question mapping is by page or instructor-drawn band; there is no automatic layout detection.
- One upload file is one paper. Several photos of one student's paper must be combined into a PDF.
- Orientation checks are heuristics.
- No approval step, correction audit or export (Sprint 2 and 3).
- Local HTTP only; NFR-06 (HTTPS) needs a reverse proxy before any real deployment.
- Accounts are created by `seed.py`; no registration or admin role.
- Deleting an exam hides it and keeps its files; deleting one paper removes its files.
