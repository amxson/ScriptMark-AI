export interface User { id: string; email: string; name: string }
export interface Criterion { id?: string; description: string; weight: number }
export interface Question {
  id: string; number: number; prompt: string; max_mark: number; model_answer: string;
  criteria: Criterion[]; rubric_total: number; complete: boolean; problems: string[];
}
export interface Exam {
  id: string; title: string; course: string; exam_date: string; total_mark: number;
  question_count: number; status: "draft" | "ready"; paper_count?: number;
}
export interface ExamDetail extends Exam { questions: Question[] }
export interface Warning { page?: number; code: string; message: string }
export interface Submission {
  id: string; label: string; filename: string;
  stage: "uploaded" | "quality_checked" | "ocr_extracted" | "ready_for_review";
  job_state: "queued" | "running" | "idle" | "failed" | "blocked";
  message: string; created_at: string; updated_at: string; page_count: number; warnings: Warning[]; needs_mapping: boolean;
  scores: { ready: number; total: number; score: number | null; max: number };
}
export interface Region { page: number; x: number; y: number; w: number; h: number }
export interface Evidence {
  criterion: string; weight: number; awarded: number | null; status: "met" | "not_met" | "unclear";
  similarity: number | null; sentence: string | null; note: string | null;
}
export interface Answer {
  id: string; question_id: string; question_number: number; prompt: string; max_mark: number;
  regions: Region[]; page_texts: { page: number; ocr: string; edited: string | null }[];
  history: { id: string; created_at: string; score: number; max_mark: number; current: boolean; changed: string[] }[];
  ocr_text: string | null; edited_text: string | null; ocr_confidence: number | null;
  ocr_model: string; score_status: "pending" | "ready" | "stale" | "no_text" | "unavailable";
  score: number | null; score_message: string; score_model: string; evidence: Evidence[];
}
export interface SubmissionDetail extends Submission {
  exam_id: string; pages: { id: string; number: number; warnings: Warning[] }[];
  answers: Answer[]; previous_id: string | null; next_id: string | null;
}
export interface UploadReport {
  accepted: Submission[]; duplicates: { filename: string }[]; rejected: { filename: string; reason: string }[];
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET") headers["X-Requested-With"] = "scriptmark";
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch("/api" + path, { method, headers, body: payload, credentials: "same-origin" });
  } catch {
    throw new ApiError("Cannot reach the server. Check that it is running and try again.", 0);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && path !== "/auth/login") window.dispatchEvent(new Event("signed-out"));
    const d = data?.detail;
    const message = typeof d === "string" ? d
      : Array.isArray(d) ? d.map((e: { loc?: unknown[]; msg: string }) => `${e.loc?.slice(1).join(" ") ?? ""}: ${e.msg}`).join("; ")
      : `The request failed (HTTP ${res.status}).`;
    throw new ApiError(message, res.status);
  }
  return data as T;
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
/** Short form of a paper's ID, for the screen. */
export const paperRef = (id: string) => `#P-${id.slice(0, 6).toUpperCase()}`;
export const mark = (n: number) => String(Math.round(n * 100) / 100);
export const isActive = (s: Submission) => s.job_state === "queued" || s.job_state === "running";
