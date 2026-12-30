import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, errorText, ExamDetail, isActive, mark, Submission, UploadReport } from "../api";
import { ConfirmDialog, ErrorBox, Loading, Modal, useLoad, usePoll } from "../ui";

interface List { items: Submission[]; counts: { total: number; ready: number; processing: number; attention: number } }

const STAGE = {
  uploaded: "Uploaded", quality_checked: "Quality checked",
  ocr_extracted: "Text extracted", ready_for_review: "Ready for review",
};
const JOB = {
  queued: "Waiting in queue", running: "Processing", idle: "Done",
  failed: "Failed", blocked: "Waiting for you",
};
const FILTERS = {
  all: ["All papers", () => true],
  ready: ["Ready for review", (s: Submission) => s.stage === "ready_for_review" && s.job_state === "idle"],
  processing: ["Processing", isActive],
  attention: ["Needs attention", (s: Submission) => s.job_state === "failed" || s.job_state === "blocked"],
} as const;

export default function Dashboard() {
  const { examId } = useParams();
  const exam = useLoad(() => api<ExamDetail>(`/exams/${examId}`), `exam${examId}`);
  const list = useLoad(() => api<List>(`/exams/${examId}/submissions`), `subs${examId}`);
  const [filter, setFilter] = useState<keyof typeof FILTERS>("all");
  const [search, setSearch] = useState("");
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState<Submission>();
  const [actionError, setActionError] = useState("");
  const [busyId, setBusyId] = useState<number>();
  usePoll(!!list.data?.items.some(isActive), list.reload);

  if (exam.error && !exam.data) return <ErrorBox message={exam.error} onRetry={exam.reload} />;
  if (!exam.data) return <Loading />;

  const act = async (s: Submission, path: string) => {
    setBusyId(s.id);
    setActionError("");
    try { await api(`/submissions/${s.id}/${path}`, "POST"); await list.reload(); }
    catch (e) { setActionError(`${s.label}: ${errorText(e)}`); }
    setBusyId(undefined);
  };

  const term = search.trim().toLowerCase();
  const rows = list.data?.items.filter((s) =>
    FILTERS[filter][1](s) && (!term || `${s.label} ${s.filename}`.toLowerCase().includes(term)));
  const counts = list.data?.counts;

  return (
    <>
      <p className="crumbs"><Link to="/">Exams</Link> / {exam.data.title}</p>
      <div className="pagehead">
        <div>
          <h1>{exam.data.title}</h1>
          <p className="muted">{exam.data.course} · {exam.data.exam_date} · {exam.data.question_count} questions · {mark(exam.data.total_mark)} marks</p>
        </div>
        <div className="actions">
          <Link className="button" to={`/exams/${examId}/questions`} data-testid="question-setup">Questions and rubrics</Link>
          <button className="primary" data-testid="upload-papers" onClick={() => setUploading(true)}>Upload papers</button>
        </div>
      </div>
      {exam.data.status === "draft" && (
        <div className="alert warn">Exam setup is incomplete. Papers can be uploaded, but answers to incomplete questions cannot be scored.</div>
      )}
      <div className="cards">
        {([["Total papers", counts?.total, "total"], ["Ready for review", counts?.ready, "ready"],
          ["Processing", counts?.processing, "processing"], ["Needs attention", counts?.attention, "attention"]] as const)
          .map(([label, n, key]) => (
            <div className="card stat" key={key} data-testid={`count-${key}`}><span>{label}</span><strong>{n ?? "—"}</strong></div>
          ))}
      </div>
      <div className="toolbar">
        <label>Status
          <select value={filter} data-testid="status-filter" onChange={(e) => setFilter(e.target.value as keyof typeof FILTERS)}>
            {Object.entries(FILTERS).map(([k, [label]]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </label>
        <label>Search
          <input type="search" placeholder="Paper name or file" value={search} data-testid="search" onChange={(e) => setSearch(e.target.value)} />
        </label>
      </div>
      {actionError && <ErrorBox message={actionError} />}
      {list.error && <ErrorBox message={list.error} onRetry={list.reload} />}
      {!list.data && !list.error && <Loading label="Loading papers…" />}
      {list.data?.items.length === 0 && <p className="state">No papers uploaded yet.</p>}
      {!!list.data?.items.length && rows?.length === 0 && <p className="state">No papers match this filter.</p>}
      {!!rows?.length && (
        <div className="tablewrap">
          <table data-testid="submission-table">
            <thead><tr><th>Paper</th><th>Stage</th><th>State</th><th>Warnings and messages</th><th>Provisional score</th><th>Actions</th></tr></thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.id} data-testid="submission-row">
                  <td><strong>{s.label}</strong><br /><span className="muted small">{s.filename} · {s.page_count} page{s.page_count === 1 ? "" : "s"}</span></td>
                  <td>{STAGE[s.stage]}</td>
                  <td><span className={`badge ${s.job_state === "failed" ? "bad" : s.job_state === "blocked" ? "warn" : s.stage === "ready_for_review" && s.job_state === "idle" ? "ok" : ""}`}>{JOB[s.job_state]}</span></td>
                  <td className="messages">
                    {s.message && <div>{s.message}</div>}
                    {s.needs_mapping && <div>Questions need to be mapped to pages.</div>}
                    {s.warnings.map((w, i) => <div key={i} className="warntext">{w.page ? `Page ${w.page}: ` : ""}{w.message}</div>)}
                  </td>
                  <td>
                    {s.scores.score === null ? <span className="muted">Not available</span> : (
                      <>{mark(s.scores.score)} / {mark(s.scores.max)}<br />
                        <span className="muted small">{s.scores.ready < s.scores.total ? `Partial: ${s.scores.ready} of ${s.scores.total} answers` : "Provisional"}</span></>
                    )}
                  </td>
                  <td>
                    <div className="actions">
                      {s.page_count > 0 && <Link className="button" to={`/submissions/${s.id}`} aria-label={`Open review for ${s.label}`}>Open review</Link>}
                      {s.job_state === "failed" && <button disabled={busyId === s.id} aria-label={`Retry ${s.label}`} onClick={() => act(s, "retry")}>Retry</button>}
                      {s.job_state === "blocked" && s.warnings.length > 0 && <button disabled={busyId === s.id} aria-label={`Process ${s.label} anyway`} onClick={() => act(s, "process-anyway")}>Process anyway</button>}
                      {s.page_count > 0 && !isActive(s) && <Link className={s.needs_mapping ? "button primary" : "button"} to={`/submissions/${s.id}/mapping`} aria-label={`Map questions for ${s.label}`}>Map questions</Link>}
                      <button className="danger" aria-label={`Delete ${s.label}`} onClick={() => setDeleting(s)}>Delete</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {uploading && <Upload examId={examId!} onClose={() => setUploading(false)} onUploaded={list.reload} />}
      {deleting && (
        <ConfirmDialog title="Delete paper" confirmLabel="Delete paper" onClose={() => setDeleting(undefined)}
          onConfirm={async () => { await api(`/submissions/${deleting.id}`, "DELETE"); await list.reload(); }}>
          <p>Delete <strong>{deleting.label}</strong> with its extracted text and scores?</p>
        </ConfirmDialog>
      )}
    </>
  );
}

const fileProblem = (f: File) =>
  !/\.(pdf|jpe?g|png)$/i.test(f.name) ? "Only PDF, JPG and PNG files are accepted." : f.size === 0 ? "The file is empty." : "";

function Upload({ examId, onClose, onUploaded }: { examId: string; onClose: () => void; onUploaded: () => Promise<void> }) {
  const [files, setFiles] = useState<File[]>([]);
  const [report, setReport] = useState<UploadReport>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const valid = files.filter((f) => !fileProblem(f));
  const add = (list: FileList | null) => {
    if (!list) return;
    const incoming = Array.from(list);
    setReport(undefined);
    setFiles((old) => [...old, ...incoming.filter((f) => !old.some((o) => o.name === f.name && o.size === f.size))]);
  };

  const send = async () => {
    setBusy(true);
    setError("");
    const body = new FormData();
    valid.forEach((f) => body.append("files", f));
    try {
      setReport(await api<UploadReport>(`/exams/${examId}/submissions`, "POST", body));
      setFiles([]);
      await onUploaded();
    } catch (e) { setError(errorText(e)); }
    setBusy(false);
  };

  return (
    <Modal title="Upload papers" onClose={onClose}>
      <p className="muted">Each file is one student's paper. PDF, JPG or PNG.</p>
      <div className={`dropzone${over ? " over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); if (!busy) add(e.dataTransfer.files); }}>
        <p>Drag files here, or</p>
        <button type="button" disabled={busy} onClick={() => input.current?.click()}>Choose files</button>
        <input ref={input} type="file" multiple hidden accept=".pdf,.jpg,.jpeg,.png" data-testid="file-input"
          onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
      </div>
      {files.length > 0 && (
        <ul className="filelist">
          {files.map((f, i) => (
            <li key={`${f.name}${f.size}`}>
              <span>{f.name} <span className="muted small">{Math.max(1, Math.round(f.size / 1024))} KB</span>
                {fileProblem(f) && <span className="errtext"> — {fileProblem(f)}</span>}</span>
              <button type="button" disabled={busy} aria-label={`Remove ${f.name}`} onClick={() => setFiles(files.filter((_, j) => j !== i))}>Remove</button>
            </li>
          ))}
        </ul>
      )}
      {error && <ErrorBox message={error} />}
      {report && (
        <div role="status" data-testid="upload-report">
          <h3>Upload result</h3>
          <p>{report.accepted.length} accepted, {report.duplicates.length} duplicate, {report.rejected.length} rejected.</p>
          <ul>
            {report.accepted.map((s) => <li key={s.id}>{s.filename}: accepted</li>)}
            {report.duplicates.map((d, i) => <li key={`d${i}`} className="warntext">{d.filename}: duplicate, already uploaded</li>)}
            {report.rejected.map((r, i) => <li key={`r${i}`} className="errtext">{r.filename}: rejected. {r.reason}</li>)}
          </ul>
        </div>
      )}
      <div className="actions end">
        <button type="button" onClick={onClose} data-testid="upload-close">Close</button>
        <button type="button" className="primary" disabled={busy || valid.length === 0} data-testid="upload-submit" onClick={send}>
          {busy ? "Uploading…" : `Upload ${valid.length || ""} file${valid.length === 1 ? "" : "s"}`}
        </button>
      </div>
    </Modal>
  );
}
