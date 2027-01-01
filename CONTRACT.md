# Shared contract (Sprint 1)

Layout: `backend/app` (FastAPI), `backend/app/pipeline` (quality, ocr, scoring, worker), `backend/tests`, `frontend` (React + TS + Vite).
Data model: `backend/app/models.py` (do not change without the coordinator). Python: `scriptmark/.venv/Scripts/python`.
API on port 8000; Vite dev server on 5173 proxies `/api`. Production: FastAPI serves `frontend/dist`.

All errors: `{"detail": "plain message"}` (422 from validation has `detail: [{loc,msg}]`).
Every non-GET request must send header `X-Requested-With: scriptmark`. Auth is an HttpOnly cookie.

## Already implemented (read `auth.py`, `exams.py`)
- POST /api/auth/login {email,password} -> {id,email,name}; POST /api/auth/logout; GET /api/auth/me
- GET /api/exams -> [Exam + paper_count]; POST /api/exams {title,course,exam_date} -> ExamDetail
- GET/PUT /api/exams/{id}; DELETE /api/exams/{id}?confirm_title=<exact title>
- POST /api/exams/{id}/questions {number,prompt,max_mark,model_answer,criteria:[{description,weight}]} -> Question
- PUT/DELETE /api/questions/{id}

Exam: {id,title,course,exam_date,total_mark,question_count,status:"draft"|"ready"}; ExamDetail adds questions:[Question]
Question: {id,number,prompt,max_mark,model_answer,criteria:[{id,description,weight}],rubric_total,complete,problems:[str]}

## To implement in `backend/app/submissions.py` (router = APIRouter(prefix="/api"))
- POST /api/exams/{id}/submissions  multipart, field `files` (many). ->
  {accepted:[Submission], duplicates:[{filename}], rejected:[{filename,reason}]}
  PDF/JPG/PNG only, checked by content; each file = one paper; label = filename stem.
- GET /api/exams/{id}/submissions -> {items:[Submission], counts:{total,ready,processing,attention}}
- GET /api/submissions/{id} -> SubmissionDetail
- GET /api/pages/{id}/image -> image/png (ownership checked)
- PUT /api/submissions/{id}/mapping {answers:[{question_id, regions:[{page,x,y,w,h}]}]} -> SubmissionDetail; re-queues OCR
- POST /api/submissions/{id}/retry -> Submission (retry the failed step)
- POST /api/submissions/{id}/process-anyway -> Submission (override quality warnings)
- DELETE /api/submissions/{id}
- PUT /api/answers/{id}/text {text} -> Answer (saves edited_text; ocr_text is never overwritten; score -> "stale")
- POST /api/answers/{id}/rescore -> Answer

IDs are UUID strings.

- POST /api/submissions/{id}/replace  multipart `file` -> Submission (swap the scan, same paper)

Submission: {updated_at, id,label,filename,stage,job_state,message,created_at,page_count,
  warnings:[{page,code,message}], needs_mapping:bool,
  scores:{ready:int,total:int,score:float|null,max:float}}
  stage: uploaded|quality_checked|ocr_extracted|ready_for_review
  job_state: queued|running|idle|failed|blocked   (blocked = waits for the instructor: quality warning or mapping)
SubmissionDetail: Submission + {exam_id, pages:[{id,number,warnings}], answers:[Answer], previous_id, next_id}
Answer: {id,question_id,question_number,prompt,max_mark,regions,ocr_text,edited_text,ocr_confidence,
  ocr_model,score_status,score,score_message,score_model,
  evidence:[{criterion,weight,awarded,status:"met"|"not_met"|"unclear",similarity,sentence,note}]}
  score_status: pending|ready|stale|no_text|unavailable
  `score` is null unless status is ready or stale. A failure is never a zero.

Default mapping on upload: one question -> all pages, whole page; page count == question count -> page i to question i;
otherwise needs_mapping=true, job_state="blocked" after the quality check.
Scoring needs a complete question; otherwise score_status="unavailable" with the reason.
