import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useParams } from "react-router-dom";
import { api, errorText, ExamDetail, mark, Question } from "../api";
import { ConfirmDialog, ErrorBox, Loading, PageHeader, rememberExam, useLoad, useUnsavedGuard } from "../ui";

export default function Questions() {
  const { examId } = useParams();
  const { data: exam, error, reload } = useLoad(() => api<ExamDetail>(`/exams/${examId}`), `q${examId}`);
  const [selected, setSelected] = useState<number | "new">();
  const [dirty, setDirty] = useState(false);
  useUnsavedGuard(dirty);
  const loaded = exam?.id;
  useEffect(() => { if (loaded) rememberExam(loaded); }, [loaded]);

  if (error && !exam) return <div className="content"><ErrorBox message={error} onRetry={reload} /></div>;
  if (!exam) return <div className="content"><Loading /></div>;

  const current = selected ?? exam.questions[0]?.id ?? "new";
  const question = exam.questions.find((q) => q.id === current);
  const select = (s: number | "new") => {
    if (s === current) return;
    if (dirty && !window.confirm("Discard unsaved changes to this question?")) return;
    setDirty(false);
    setSelected(s);
  };

  const parts = exam.questions.map((q) => `Q${q.number}: ${mark(q.max_mark)}`).join(" + ");
  return (
    <>
      <PageHeader title={`Question & Weighted Rubric Setup — ${exam.course}`}
        crumbs={<><Link to="/">Exams</Link> / <Link to={`/exams/${examId}`}>{exam.title}</Link> / Questions</>}
        sub={<span data-testid="exam-total">
          Calculated exam total: <strong>{mark(exam.total_mark)} marks</strong>{parts && ` (${parts})`}{" "}
          <span className={`pill ${exam.status === "ready" ? "ok" : "warn"}`}>{exam.status === "ready" ? "Ready" : "Draft"}</span>
        </span>}>
        <button data-testid="add-question" onClick={() => select("new")}>+ Add Question</button>
        <button className="primary" type="submit" form="question-form" data-testid="save-question">Save Question</button>
      </PageHeader>
      <div className="content">
        {error && <ErrorBox message={error} onRetry={reload} />}
        <div className="setup">
          <nav aria-label="Questions" className="card">
            <div className="qhead">
              <h2>Questions ({exam.questions.length})</h2>
              <span className={`pill ${exam.status === "ready" ? "ok" : "warn"}`}>Total: {mark(exam.total_mark)}</span>
            </div>
            <div className="qlist">
              {exam.questions.map((q) => (
                <button key={q.id} className={q.id === current ? "selected" : ""} aria-current={q.id === current} onClick={() => select(q.id)}>
                  <span className="qrow">Question {q.number}
                    <span className={`pill ${q.complete ? "ok" : "warn"}`}>{mark(q.rubric_total)} / {mark(q.max_mark)} pts</span>
                  </span>
                  <span className="excerpt">{q.prompt}</span>
                  <span className="sr-only">{q.complete ? "Complete" : "Incomplete"}</span>
                </button>
              ))}
              {exam.questions.length === 0 && <p className="state">No questions yet.</p>}
            </div>
          </nav>
          <QuestionForm key={current} examId={examId!} question={question}
            nextNumber={Math.max(0, ...exam.questions.map((q) => q.number)) + 1}
            dirty={dirty} setDirty={setDirty}
            onSaved={async (q) => { setDirty(false); await reload(); setSelected(q.id); }}
            onDeleted={async () => { setDirty(false); await reload(); setSelected(undefined); }} />
        </div>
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
    <form id="question-form" className="card pad" onChange={() => setSaved(false)} onSubmit={async (e) => {
      if (e.target !== e.currentTarget) return;
      e.preventDefault();
      if (busy) return;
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
      <div className="editorhead">
        <h2>{question ? `Editing Question ${question.number}` : "New Question"}</h2>
        <span className={`pill ${rows.length && maxNum > 0 && !mismatch ? "ok" : "warn"}`} role="status" data-testid="rubric-total">
          Rubric sum: {mark(total)} / {maxNum > 0 ? mark(maxNum) : "—"} · {!rows.length || maxNum <= 0 ? "Incomplete" : mismatch ? "Mismatch" : "Valid"}
        </span>
      </div>
      {mismatch && <div className="alert warn">The rubric total does not match the maximum mark. The question stays a draft until it does.</div>}
      {question && !question.complete && !dirty && (
        <div className="alert warn"><ul>{question.problems.map((p) => <li key={p}>{p}</li>)}</ul></div>
      )}
      <div className="promptrow">
        <label><span className="caps">Question prompt</span>
          <textarea rows={2} required value={prompt} data-testid="question-prompt" onChange={(e) => change(setPrompt)(e.target.value)} />
        </label>
        <div>
          <label><span className="caps">Maximum mark</span>
            <input type="number" min={0.01} max={1000} step="any" required value={max} data-testid="question-max" onChange={(e) => change(setMax)(e.target.value)} />
          </label>
          <label><span className="caps">Question number</span>
            <input type="number" min={1} step={1} required value={number} data-testid="question-number" onChange={(e) => change(setNumber)(e.target.value)} />
          </label>
        </div>
      </div>
      <label><span className="caps">Reference model answer</span>
        <textarea rows={4} value={model} data-testid="model-answer" onChange={(e) => change(setModel)(e.target.value)} />
      </label>
      <div className="rubrichead">
        <span className="caps">Weighted rubric criteria{maxNum > 0 && ` (sum must equal ${mark(maxNum)})`}</span>
        <button type="button" className="link" data-testid="add-criterion" onClick={() => change(setRows)([...rows, { key: ++rowKey, description: "", weight: "" }])}>+ Add Criterion</button>
      </div>
      {rows.length === 0 && <p className="muted">No criteria yet. Add the points a full answer must cover.</p>}
      {rows.map((r, i) => (
        <div className="criterion" key={r.key}>
          <span aria-hidden="true">{i + 1}.</span>
          <input required aria-label={`Criterion ${i + 1}`} placeholder="What a full answer must say" value={r.description} data-testid="criterion-description" onChange={(e) => setRow(r.key, { description: e.target.value })} />
          <input type="number" min={0.01} max={1000} step="any" required aria-label={`Marks for criterion ${i + 1}`} placeholder="pts" value={r.weight} data-testid="criterion-weight" onChange={(e) => setRow(r.key, { weight: e.target.value })} />
          <button type="button" className="sm icon" aria-label={`Remove criterion ${i + 1}`} onClick={() => change(setRows)(rows.filter((x) => x.key !== r.key))}>✕</button>
        </div>
      ))}
      {error && <ErrorBox message={error} />}
      {busy && <p className="muted" role="status">Saving…</p>}
      {saved && <p className="oktext" role="status">Question saved.</p>}
      {question && (
        <div className="actions end">
          <button type="button" className="danger" data-testid="delete-question" onClick={() => setConfirming(true)}>Delete question</button>
        </div>
      )}
      {confirming && question && createPortal(
        <ConfirmDialog title="Delete question" confirmLabel="Delete question" onClose={() => setConfirming(false)}
          onConfirm={async () => { await api(`/questions/${question.id}`, "DELETE"); await onDeleted(); }}>
          <p>Delete question {question.number}, its rubric, and any answers and scores recorded for it?</p>
        </ConfirmDialog>, document.body)}
    </form>
  );
}
