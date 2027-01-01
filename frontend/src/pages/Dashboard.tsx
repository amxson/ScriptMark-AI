import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, errorText, ExamDetail, isActive, mark, paperRef, Submission } from "../api";
import { ago, ConfirmDialog, ErrorBox, Loading, PageHeader, rememberExam, useLoad, usePoll } from "../ui";
import { ReplaceDialog, UploadDialog } from "./Upload";

interface List { items: Submission[]; counts: { total: number; ready: number; processing: number; attention: number } }

const STAGE = {
  uploaded: "Uploaded", quality_checked: "Quality Checked",
  ocr_extracted: "OCR Extracted", ready_for_review: "Ready for Review",
};
const FLAG: Record<string, string> = {
  blur: "Blur", dark: "Dark", blank: "Blank", rotated: "Sideways", skew: "Tilt", upside_down: "Upside Down",
};
const isReady = (s: Submission) => s.stage === "ready_for_review" && s.job_state === "idle";
const needsAttention = (s: Submission) => s.job_state === "failed" || s.job_state === "blocked";
const flagged = (s: Submission) => s.job_state === "blocked" && s.warnings.length > 0;
const FILTERS = {
  all: ["All", () => true],
  ready: ["Ready", isReady],
  processing: ["Processing", isActive],
  attention: ["Needs Attention", needsAttention],
} as const;

/** What to show in the pipeline column: the last completed stage, plus what is happening now. */
function pipeline(s: Submission): { tone: string; label: string; note: string } {
  if (flagged(s)) {
    const names = [...new Set(s.warnings.map((w) => FLAG[w.code] ?? "Quality"))];
    return { tone: "bad", label: `${STAGE[s.stage]} (${names.join(", ")} Flagged)`, note: "Waiting for you" };
  }
  if (s.job_state === "blocked") return { tone: "warn", label: `${STAGE[s.stage]} (Needs Mapping)`, note: "Waiting for you" };
  if (s.job_state === "failed") return { tone: "bad", label: `${STAGE[s.stage]} (Failed)`, note: "Failed" };
  if (s.job_state === "queued") return { tone: "info", label: STAGE[s.stage], note: "Waiting in queue" };
  if (s.job_state === "running") return { tone: "info", label: STAGE[s.stage], note: "Processing…" };
  return { tone: s.stage === "ready_for_review" ? "ok" : "info", label: STAGE[s.stage], note: "" };
}

function Score({ s }: { s: Submission }) {
  const { score, max, ready, total } = s.scores;
  if (isActive(s)) return <span className="muted">Preparing recommendation…</span>;
  if (flagged(s)) return <span className="errtext">Unavailable (Quality Gate)</span>;
  if (s.job_state === "blocked") return <span className="warntext">Unavailable (needs mapping)</span>;
  if (score === null) return <span className="muted">Not available</span>;
  return (
    <div>
      <span className="nowrap"><strong>{mark(score)} / {mark(max)}</strong> <span className="pill warn">Provisional</span></span>
      {ready < total && <div className="small muted">Partial: {ready} of {total} answers</div>}
    </div>
  );
}

export default function Dashboard() {
  const { examId } = useParams();
  const exam = useLoad(() => api<ExamDetail>(`/exams/${examId}`), `exam${examId}`);
  const list = useLoad(() => api<List>(`/exams/${examId}/submissions`), `subs${examId}`);
  const [params, setParams] = useSearchParams();
  const [filter, setFilter] = useState<keyof typeof FILTERS>("all");
  const [search, setSearch] = useState("");
  const [deleting, setDeleting] = useState<Submission>();
  const [replacing, setReplacing] = useState<Submission>();
  const [actionError, setActionError] = useState("");
  const [busyId, setBusyId] = useState<string>();
  usePoll(!!list.data?.items.some(isActive), list.reload);
  const loaded = exam.data?.id;
  useEffect(() => { if (loaded) rememberExam(loaded); }, [loaded]);

  if (exam.error && !exam.data) return <div className="content"><ErrorBox message={exam.error} onRetry={exam.reload} /></div>;
  if (!exam.data) return <div className="content"><Loading /></div>;
  const x = exam.data;

  const act = async (s: Submission, path: string) => {
    setBusyId(s.id);
    setActionError("");
    try { await api(`/submissions/${s.id}/${path}`, "POST"); await list.reload(); }
    catch (e) { setActionError(`${s.label}: ${errorText(e)}`); }
    setBusyId(undefined);
  };

  const term = search.trim().toLowerCase();
  const items = list.data?.items ?? [];
  const rows = items.filter((s) =>
    FILTERS[filter][1](s) && (!term || `${paperRef(s.id)} ${s.label} ${s.filename}`.toLowerCase().includes(term)));
  const counts = list.data?.counts;
  const updated = items.map((s) => s.updated_at).sort().at(-1);
  const cards = [
    ["total", "Total Uploaded Papers", counts?.total, "", `Linked to ${x.course}`],
    ["ready", "Ready for Review", counts?.ready, "ok", "Scans & OCR paired"],
    ["processing", "Processing", counts?.processing, "warn", "OCR & scoring queue"],
    ["attention", "Needs Attention", counts?.attention, "bad", "Flagged or failed"],
  ] as const;

  return (
    <>
      <PageHeader title={`${x.course} — ${x.title}`} crumbs={<><Link to="/">Exams</Link> / Dashboard</>}
        sub={<>Exam status: <strong className={x.status === "ready" ? "oktext" : "warntext"}>
          {x.status === "ready" ? "Ready" : "Draft"} ({x.question_count} question{x.question_count === 1 ? "" : "s"} · {mark(x.total_mark)} marks)
        </strong> · {x.exam_date}{updated && ` · Updated ${ago(updated)}`}</>}>
        <Link className="button" to={`/exams/${examId}/questions`} data-testid="question-setup">Edit Questions & Rubric</Link>
        <button className="primary" data-testid="upload-papers" onClick={() => setParams({ upload: "1" })}>+ Upload Papers</button>
      </PageHeader>
      <div className="content">
        {x.status === "draft" && (
          <div className="alert warn">Exam setup is incomplete. Papers can be uploaded, but answers to incomplete questions cannot be scored.</div>
        )}
        <div className="kpis">
          {cards.map(([key, label, n, tone, note]) => (
            <div className={`card kpi ${tone}`} key={key} data-testid={`count-${key}`}>
              <span>{label}</span><strong>{n ?? "—"}</strong><small>{note}</small>
            </div>
          ))}
        </div>
        {actionError && <ErrorBox message={actionError} />}
        {list.error && <ErrorBox message={list.error} onRetry={list.reload} />}
        <section className="card" aria-label="Papers">
          <div className="filterbar">
            <input type="search" aria-label="Search papers" placeholder="Search by student ID or paper #…" value={search}
              data-testid="search" onChange={(e) => setSearch(e.target.value)} />
            <div className="chips" role="group" aria-label="Filter by status" data-testid="status-filter">
              {Object.entries(FILTERS).map(([k, [label, test]]) => (
                <button key={k} aria-pressed={filter === k} data-testid={`filter-${k}`} onClick={() => setFilter(k as keyof typeof FILTERS)}>
                  {label} ({items.filter(test).length})
                </button>
              ))}
            </div>
          </div>
          {!list.data && !list.error && <Loading label="Loading papers…" />}
          {list.data && items.length === 0 && <p className="state">No papers uploaded yet. Use “Upload Papers” to add scans.</p>}
          {!!items.length && rows.length === 0 && <p className="state">No papers match this filter.</p>}
          {!!rows.length && (
            <table className="stackable" data-testid="submission-table">
              <thead><tr><th>Paper ID</th><th>Student Ref</th><th>Pipeline State</th><th>Provisional AI Score</th><th>Last Updated</th><th>Action</th></tr></thead>
              <tbody>
                {rows.map((s) => {
                  const state = pipeline(s);
                  const pages = `${s.page_count} page${s.page_count === 1 ? "" : "s"}`;
                  return (
                    <tr key={s.id} data-testid="submission-row">
                      <td data-label="Paper ID"><strong title={s.id}>{paperRef(s.id)}</strong></td>
                      <td data-label="Student Ref"><div>{s.label}<div className="small muted">{s.filename} · {pages}</div></div></td>
                      <td data-label="Pipeline State" className="messages">
                        <div>
                          <span className={`pill ${state.tone}`}>{state.label}</span>
                          {state.note && <div className="notes muted">{state.note}</div>}
                          {s.message && <div className="notes">{s.message}</div>}
                          {s.warnings.map((w, i) => <div key={i} className="notes warntext">{w.page ? `Page ${w.page}: ` : ""}{w.message}</div>)}
                        </div>
                      </td>
                      <td data-label="AI Score"><Score s={s} /></td>
                      <td data-label="Last Updated" className="nowrap">{ago(s.updated_at)}</td>
                      <td data-label="Action">
                        <div className="rowactions">
                          {flagged(s) || s.job_state === "failed" ? (
                            <button className="sm danger" aria-label={`Replace scan of ${s.label}`} onClick={() => setReplacing(s)}>Replace Scan</button>
                          ) : s.needs_mapping && !isActive(s) ? (
                            <Link className="button primary sm" to={`/submissions/${s.id}/mapping`} aria-label={`Map questions for ${s.label}`}>Map Questions</Link>
                          ) : isReady(s) ? (
                            <Link className="button primary sm" to={`/submissions/${s.id}`} aria-label={`Open review for ${s.label}`}>Open Review</Link>
                          ) : (
                            <Link className="button sm" to={`/submissions/${s.id}`} aria-label={`View status of ${s.label}`}>View Status</Link>
                          )}
                          {s.job_state === "failed" && <button className="sm" disabled={busyId === s.id} aria-label={`Retry ${s.label}`} onClick={() => act(s, "retry")}>Retry</button>}
                          {flagged(s) && <button className="sm" disabled={busyId === s.id} aria-label={`Process ${s.label} anyway`} onClick={() => act(s, "process-anyway")}>Process Anyway</button>}
                          {needsAttention(s) && s.page_count > 0 && <Link className="button sm" to={`/submissions/${s.id}`} aria-label={`View scan of ${s.label}`}>View</Link>}
                          {!isActive(s) && <button className="sm icon danger" title="Delete paper" aria-label={`Delete ${s.label}`} onClick={() => setDeleting(s)}>✕</button>}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </section>
      </div>
      {params.get("upload") === "1" && (
        <UploadDialog examId={examId!} examTitle={`${x.course} — ${x.title}`} onClose={() => setParams({}, { replace: true })} onUploaded={list.reload} />
      )}
      {replacing && <ReplaceDialog paper={replacing} onClose={() => setReplacing(undefined)} onReplaced={list.reload} />}
      {deleting && (
        <ConfirmDialog title="Delete paper" confirmLabel="Delete paper" onClose={() => setDeleting(undefined)}
          onConfirm={async () => { await api(`/submissions/${deleting.id}`, "DELETE"); await list.reload(); }}>
          <p>Delete <strong>{deleting.label}</strong> with its extracted text and scores?</p>
        </ConfirmDialog>
      )}
    </>
  );
}
