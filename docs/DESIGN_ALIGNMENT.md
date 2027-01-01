# How the application follows the design document

The submitted design document is not changed. This lists what follows it and what still differs.

## Follows it

| Design | Application |
|---|---|
| React/TypeScript, FastAPI, Python AI and OpenCV | Same |
| PostgreSQL 16 | PostgreSQL 16, run from the project folder |
| Ten ERD tables and their columns, UUID keys | Same tables; see `backend/app/models.py` |
| Separate ModelAnswer, one per question | `model_answers` |
| Audit logs | Written for create, update, delete and review. No screen for them (Audit & Exports is a later sprint). |
| Four processing states | Uploaded, QualityChecked, OCRExtracted, ReadyForReview |
| Saved OCR used, otherwise read when the paper is opened | Both; a background worker usually has read it already |
| Grayscale, blur, dark, blank, deskew, denoise, contrast, binarise; OCR time limit | Same; binarising is used to find text lines, TrOCR reads grayscale lines |
| TrOCR base | Default |
| Argon2 or bcrypt, session tokens | Argon2, random session token in an HttpOnly cookie |
| HTTPS with TLS 1.3 | `start.ps1 -Https`, self-signed certificate |
| Four UI screens (Figures 4.9 to 4.12) | Same layout, with real data |

## Differs, and why

- **Scoring model.** Sentence-BERT is included (`-SentenceBert`) but DeBERTa is the default: mean absolute error 1.90 against 1.00 marks on 30 test answers.
- **Two support tables** beyond the ten: `sessions` (sign-in) and `answer_mappings` (which part of which page answers which question).
- **Extra columns** for the job queue, file handling and login lockout.
- **Background processing.** The design's sequence diagram is synchronous. Reading takes too long to hold every upload, so a worker does it and the screen polls.
- **Module names** differ from the component diagram: `auth.py`, `exams.py`, `submissions.py`, `pipeline/`.
- **Admin role** exists as a value only; it has no screens.
- **Upload dialog** reports a format check before upload; quality is checked after upload.

## Not measured or not done

- HTTPS on a public server; a trusted certificate.
- CER and WER on IAM, and accuracy on real student handwriting.
- Scoring error against instructors' marks (only against marks written during development).
- 10 s per page: typical 9.5 s, worst 11.9 s on this laptop, for pages of 3 to 6 lines. 5 s per answer: met (1.2 s).
- Tested on Windows with Microsoft Edge only, not Firefox, Safari, macOS or Linux.
