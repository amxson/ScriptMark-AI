import { useState } from "react";
import { createPortal } from "react-dom";
import { Link, useParams } from "react-router-dom";
import { api, errorText, ExamDetail, mark, Question } from "../api";
import { ConfirmDialog, ErrorBox, Loading, useLoad, useUnsavedGuard } from "../ui";

export default function Questions() {
  const { examId } = useParams();
  const { data: exam, error, reload } = useLoad(() => api<ExamDetail>(`/exams/${examId}`), `q${examId}`);
  const [selected, setSelected] = useState<number | "new">();
  const [dirty, setDirty] = useState(false);
  useUnsavedGuard(dirty);

  if (error && !exam) return <ErrorBox message={error} onRetry={reload} />;
  if (!exam) return <Loading />;

  const current = selected ?? exam.questions[0]?.id ?? "new";
  const question = exam.questions.find((q) => q.id === current);
  const select = (s: number | "new") => {
    if (s === current) return;
    if (dirty && !window.confirm("Discard unsaved changes to this question?")) return;
    setDirty(false);
    setSelected(s);
  };

  return (
    <>
      <p className="crumbs"><Link to="/">Exams</Link> / <Link to={`/exams/${examId}`}>{exam.title}</Link> / Questions</p>
      <div className="pagehead">
        <div>
          <h1>Questions and rubrics</h1>
          <p className="muted" data-testid="exam-total">
            Exam total: {mark(exam.total_mark)} marks ·{" "}
            <span className={`badge ${exam.status === "ready" ? "ok" : "warn"}`}>{exam.status === "ready" ? "Ready" : "Draft"}</span>
          </p>
        </div>
        <Link className="button" to={`/exams/${examId}`}>Go to papers</Link>
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      <div className="split setup">
        <nav aria-label="Questions" className="qlist">
          {exam.questions.map((q) => (
            <button key={q.id} className={q.id === current ? "selected" : ""} aria-current={q.id === current} onClick={() => select(q.id)}>
              <span>Question {q.number} · {mark(q.max_mark)} marks</span>
              <span className={`badge ${q.complete ? "ok" : "warn"}`}>{q.complete ? "Complete" : "Incomplete"}</span>
            </button>
          ))}
          {exam.questions.length === 0 && <p className="muted">No questions yet.</p>}
          <button data-testid="add-question" className={current === "new" ? "selected" : ""} onClick={() => select("new")}>+ Add question</button>
        </nav>
        <QuestionForm key={current} examId={examId!} question={question}
          nextNumber={Math.max(0, ...exam.questions.map((q) => q.number)) + 1}
          dirty={dirty} setDirty={setDirty}
          onSaved={async (q) => { setDirty(false); await reload(); setSelected(q.id); }}
          onDeleted={async () => { setDirty(false); await reload(); setSelected(undefined); }} />
      </div>
    </>
  );
}

interface Row { key: number; description: string; weight: string }
let rowKey = 0;

function QuestionForm({ examId, question, nextNumber, dirty, setDirty, onSaved, onDeleted }: {
  examId: string; question?: Question; nextNumber: number; dirty: boolean; setDirty: (d: boolean) => void;
  onSaved: (q: Question) => Promise<void>; onDeleted: () => Promise<void>;
}) {
  const [number, setNumber] = useState(String(question?.number ?? nextNumber));
  const [prompt, setPrompt] = useState(question?.prompt ?? "");
  const [max, setMax] = useState(question ? String(question.max_mark) : "");
  const [model, setModel] = useState(question?.model_answer ?? "");
  const [rows, setRows] = useState<Row[]>(() =>
    (question?.criteria ?? []).map((c) => ({ key: ++rowKey, description: c.description, weight: String(c.weight) })));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const total = rows.reduce((t, r) => t + (Number(r.weight) || 0), 0);
  const maxNum = Number(max);
  const mismatch = rows.length > 0 && maxNum > 0 && Math.abs(total - maxNum) > 1e-4;
  const change = <T,>(set: (v: T) => void) => (v: T) => { set(v); setDirty(true); setSaved(false); };
  const setRow = (key: number, patch: Partial<Row>) => change(setRows)(rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));

  return (
    <form className="card" onChange={() => setSaved(false)} onSubmit={async (e) => {
      if (e.target !== e.currentTarget) return;
      e.preventDefault();
      setBusy(true);
      setError("");
      try {
        const q = await api<Question>(question ? `/questions/${question.id}` : `/exams/${examId}/questions`, question ? "PUT" : "POST", {
          number: Number(number), prompt, max_mark: maxNum, model_answer: model,
          criteria: rows.map((r) => ({ description: r.description, weight: Number(r.weight) })),
        });
        setSaved(true);
        setBusy(false);
        await onSaved(q);
      } catch (err) { setError(errorText(err)); setBusy(false); }
    }}>
      <h2>{question ? `Question ${question.number}` : "New question"}</h2>
      {question && !question.complete && !dirty && (
        <div className="alert warn"><ul>{question.problems.map((p) => <li key={p}>{p}</li>)}</ul></div>
      )}
      <div className="row">
        <label>Question number
          <input type="number" min={1} step={1} required value={number} data-testid="question-number" onChange={(e) => change(setNumber)(e.target.value)} />
        </label>
        <label>Maximum mark
          <input type="number" min={0.01} max={1000} step="any" required value={max} data-testid="question-max" onChange={(e) => change(setMax)(e.target.value)} />
        </label>
      </div>
      <label>Question prompt
        <textarea rows={3} required value={prompt} data-testid="question-prompt" onChange={(e) => change(setPrompt)(e.target.value)} />
      </label>
      <label>Model answer
        <textarea rows={5} value={model} data-testid="model-answer" onChange={(e) => change(setModel)(e.target.value)} />
      </label>
      <fieldset>
        <legend>Weighted rubric</legend>
        {rows.length === 0 && <p className="muted">No criteria yet. Add the points a full answer must cover.</p>}
        {rows.map((r, i) => (
          <div className="criterion" key={r.key}>
            <label>Criterion {i + 1}
              <input required value={r.description} data-testid="criterion-description" onChange={(e) => setRow(r.key, { description: e.target.value })} />
            </label>
            <label>Marks
              <input type="number" min={0.01} max={1000} step="any" required value={r.weight} data-testid="criterion-weight" onChange={(e) => setRow(r.key, { weight: e.target.value })} />
            </label>
            <button type="button" aria-label={`Remove criterion ${i + 1}`} onClick={() => change(setRows)(rows.filter((x) => x.key !== r.key))}>Remove</button>
          </div>
        ))}
        <button type="button" data-testid="add-criterion" onClick={() => change(setRows)([...rows, { key: ++rowKey, description: "", weight: "" }])}>Add criterion</button>
        <p className={mismatch ? "warntext" : "muted"} role="status" data-testid="rubric-total">
          Rubric total: {mark(total)} / {maxNum > 0 ? mark(maxNum) : "—"} marks
          {mismatch && ". The rubric does not match the maximum mark; the question stays a draft until it does."}
        </p>
      </fieldset>
      {error && <ErrorBox message={error} />}
      {saved && <p className="oktext" role="status">Question saved.</p>}
      <div className="actions end">
        {question && <button type="button" className="danger" data-testid="delete-question" onClick={() => setConfirming(true)}>Delete question</button>}
        <button className="primary" disabled={busy} data-testid="save-question">{busy ? "Saving…" : "Save question"}</button>
      </div>
      {confirming && question && createPortal(
        <ConfirmDialog title="Delete question" confirmLabel="Delete question" onClose={() => setConfirming(false)}
          onConfirm={async () => { await api(`/questions/${question.id}`, "DELETE"); await onDeleted(); }}>
          <p>Delete question {question.number}, its rubric, and any answers and scores recorded for it?</p>
        </ConfirmDialog>, document.body)}
    </form>
  );
}
