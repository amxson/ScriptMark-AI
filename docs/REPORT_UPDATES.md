# Report diagrams and text to update

Compared with the images in the main Google Doc and in the two member documents on 2026-12-30. Figure numbers follow each source; **the main list and Daniel's section both use 4.5 to 4.10 for different figures, so renumber when merging.**

## Must change (they contradict the app)

| Where | Now says | Change to |
|---|---|---|
| Daniel, sequence diagram (his Figure 4.5) and its two paragraphs | The viewer request runs OCR synchronously if none is saved | A background worker runs checks, OCR and scoring after upload; the viewer only reads. Diagram 1 below |
| Main, Figure 3.3b (Level 1 DFD), Table 3.13 row 4.0 and "Process Flow and Caching Behavior" | Process 4.0 invokes 3.0 synchronously when text is missing; 3.0 runs within C.timeout | 3.0 is triggered by the job queue; 4.0 only reads D3; there is no timeout |
| Main, Figure 3.3a (Level 0 DFD) | "Authorized OCR request" | "Authorized paper request" |
| Amar, class diagram (Figure 4.4) | ModelAnswer is its own class; UUID ids; User has a role | `model_answer` is an attribute of Question; integer ids; no role; Exam also has course and date; `status` and `totalMark` are derived, not stored |
| Main, Figure 3.1 (use cases) and UC-01/UC-02 | Admin actor | No admin exists. Remove it or mark it as later work |

## Should change (partly different)

| Where | Difference |
|---|---|
| Main/Amar, activity diagram (Figure 3.2) | An incomplete question **is** saved, as a draft. There is no "Finish exam setup" action: the exam becomes Ready automatically |
| Daniel, state diagram (his Figure 4.6) | The four stages are right. Add that processing state (queued, running, done, failed, waiting) is stored separately, "Process anyway" overrides a quality warning, and re-mapping returns a paper to Quality Checked |
| Daniel, wireframes 4.7 to 4.10 | No sort control or Submissions/Help menu; dashboard has Stage and State columns; "Fix upload" is "Process anyway"; the viewer has a question selector, editable text with Save, Recalculate and recommendation history |
| Main, Table 3.13 row 2.0 and store D2 | Only straightened page images are stored, not grayscale or binarised variants |
| Main, UC-02 | No academic year field; delete is confirmed by typing the title; files are kept (soft delete) |
| Main, UC-03 and FR-10 | "approved" status belongs to Sprint 2 |

Also the report text: it proposes sentence embeddings for scoring (RQ2, Section 2.3). The app now awards marks with an entailment model; describe both and the comparison in `SCORING.md`.

## Missing from the report

The main document lists Figures 4.1 to 4.10 and Table 4.1, but the system design tab was empty when checked. Diagrams 2 and 3 below can fill the architecture and data model figures. Section 1.2 also still has a "[Group to add here...]" placeholder.

## Diagram 1: processing and review sequence

```mermaid
sequenceDiagram
    actor I as Instructor
    participant UI as Web UI
    participant API as FastAPI
    participant DB as Database and files
    participant W as Worker
    I->>UI: Upload papers
    UI->>API: POST files
    API->>DB: Store originals, page images, job = queued
    API-->>UI: Accepted, duplicates, rejected
    W->>DB: Claim queued paper (job = running)
    W->>DB: Quality check (stage = Quality Checked)
    alt page fails a check
        W->>DB: job = waiting for instructor, with warnings
    else passes or overridden
        W->>DB: OCR text per page (stage = OCR Extracted)
        W->>DB: Provisional scores and history (stage = Ready for Review)
    end
    loop while queued or running
        UI->>API: GET submissions (every 3 s)
        API-->>UI: Stage and state
    end
    I->>UI: Open review
    UI->>API: GET submission detail
    API->>DB: Check ownership, read saved results
    API-->>UI: Scan, text per page, score, evidence, history
```

## Diagram 2: architecture

```mermaid
flowchart LR
    B[Browser: React and TypeScript] -->|same origin, session cookie| A[FastAPI]
    A --> D[(SQLite via SQLAlchemy)]
    A --> F[Local file storage]
    W[Worker thread] --> D
    W --> F
    W --> Q[OpenCV quality checks]
    W --> O[TrOCR handwriting model]
    W --> S[Entailment scoring, MiniLM fallback]
```

## Diagram 3: data model

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o{ exams : owns
    exams ||--o{ questions : contains
    questions ||--o{ rubric_criteria : has
    exams ||--o{ submissions : receives
    submissions ||--o{ pages : has
    submissions ||--o{ answers : has
    questions ||--o{ answers : "answered by"
    answers ||--o{ score_records : "history"
```
