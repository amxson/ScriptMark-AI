import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, Exam, ExamDetail, errorText, mark } from "../api";
import { ConfirmDialog, ErrorBox, Loading, Modal, useLoad } from "../ui";

export default function ExamList() {
  const { data, error, reload } = useLoad(() => api<Exam[]>("/exams"), "exams");
  const [editing, setEditing] = useState<Exam | "new">();
  const [deleting, setDeleting] = useState<Exam>();
  const [typed, setTyped] = useState("");
  return (
    <>
      <div className="pagehead">
        <h1>Exams</h1>
        <button className="primary" data-testid="new-exam" onClick={() => setEditing("new")}>New exam</button>
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!data && !error && <Loading />}
      {data?.length === 0 && <p className="state">No exams yet. Create one to add questions and upload papers.</p>}
      {!!data?.length && (
        <div className="tablewrap">
          <table data-testid="exam-table">
            <thead><tr><th>Title</th><th>Course</th><th>Date</th><th>Questions</th><th>Total mark</th><th>Papers</th><th>Setup</th><th>Actions</th></tr></thead>
            <tbody>
              {data.map((x) => (
                <tr key={x.id}>
                  <td><Link to={`/exams/${x.id}`}>{x.title}</Link></td>
                  <td>{x.course}</td><td>{x.exam_date}</td><td>{x.question_count}</td>
                  <td>{mark(x.total_mark)}</td><td>{x.paper_count ?? 0}</td>
                  <td><span className={`badge ${x.status === "ready" ? "ok" : "warn"}`}>{x.status === "ready" ? "Ready" : "Draft"}</span></td>
                  <td className="actions">
                    <button aria-label={`Edit ${x.title}`} onClick={() => setEditing(x)}>Edit</button>
                    <button className="danger" aria-label={`Delete ${x.title}`} onClick={() => { setTyped(""); setDeleting(x); }}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing && <ExamForm exam={editing === "new" ? undefined : editing} onClose={() => setEditing(undefined)} onSaved={reload} />}
      {deleting && (
        <ConfirmDialog title="Delete exam" confirmLabel="Delete exam" disabled={typed !== deleting.title}
          onClose={() => setDeleting(undefined)}
          onConfirm={async () => {
            await api(`/exams/${deleting.id}?confirm_title=${encodeURIComponent(deleting.title)}`, "DELETE");
            await reload();
          }}>
          <p>This removes <strong>{deleting.title}</strong> and its papers from your workspace. Type the exam title to confirm.</p>
          <label>Exam title
            <input value={typed} data-testid="delete-confirm-title" onChange={(e) => setTyped(e.target.value)} />
          </label>
        </ConfirmDialog>
      )}
    </>
  );
}

function ExamForm({ exam, onClose, onSaved }: { exam?: Exam; onClose: () => void; onSaved: () => Promise<void> }) {
  const [form, setForm] = useState({ title: exam?.title ?? "", course: exam?.course ?? "", exam_date: exam?.exam_date ?? "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const field = (k: keyof typeof form) => ({
    required: true, value: form[k], maxLength: 200, "data-testid": `exam-${k}`,
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value }),
  });
  return (
    <Modal title={exam ? "Edit exam" : "New exam"} onClose={onClose}>
      <form onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        try {
          const saved = await api<ExamDetail>(exam ? `/exams/${exam.id}` : "/exams", exam ? "PUT" : "POST", form);
          if (!exam) navigate(`/exams/${saved.id}/questions`);
          else { await onSaved(); onClose(); }
        } catch (err) { setError(errorText(err)); setBusy(false); }
      }}>
        <label>Title<input {...field("title")} /></label>
        <label>Course<input {...field("course")} /></label>
        <label>Exam date<input type="date" {...field("exam_date")} /></label>
        {error && <ErrorBox message={error} />}
        <div className="actions end">
          <button type="button" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={busy} data-testid="exam-save">Save exam</button>
        </div>
      </form>
    </Modal>
  );
}
