import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, errorText, ExamDetail, isActive, mark, Region, SubmissionDetail } from "../api";
import { ErrorBox, Loading, PageHeader, useLoad, useUnsavedGuard } from "../ui";

export default function Mapping() {
  const { submissionId } = useParams();
  const { data, error, reload } = useLoad(async () => {
    const sub = await api<SubmissionDetail>(`/submissions/${submissionId}`);
    return { sub, exam: await api<ExamDetail>(`/exams/${sub.exam_id}`) };
  }, `m${submissionId}`);
  if (error && !data) return <div className="content"><ErrorBox message={error} onRetry={reload} /></div>;
  if (!data) return <div className="content"><Loading /></div>;
  return <Editor key={data.sub.id} sub={data.sub} exam={data.exam} />;
}

interface Band { page: number; top: string; bottom: string; x: number; w: number }
type Bands = Record<string, Band[]>;
const pct = (n: number) => String(Math.round(n * 1000) / 10);
const validBand = (b: Band) => b.top !== "" && b.bottom !== "" && Number(b.top) >= 0 && Number(b.bottom) <= 100 && Number(b.top) < Number(b.bottom);

function Editor({ sub, exam }: { sub: SubmissionDetail; exam: ExamDetail }) {
  const [bands, setBands] = useState<Bands>(() => Object.fromEntries(sub.answers.map((a) => [a.question_id,
    a.regions.map((r) => ({ page: r.page, top: pct(r.y), bottom: pct(r.y + r.h), x: r.x, w: r.w }))])));
  const [preview, setPreview] = useState<{ question: string; page: number }>({ question: exam.questions[0]?.id, page: 1 });
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  useUnsavedGuard(dirty);
  const [done, setDone] = useState(false);
  // Declared after the guard so the guard is released before we leave.
  useEffect(() => { if (done) navigate(`/exams/${sub.exam_id}`); }, [done, navigate, sub.exam_id]);

  const change = (question: string, next: Band[]) => {
    setBands({ ...bands, [question]: next.sort((a, b) => a.page - b.page) });
    setDirty(true);
  };
  const mapped = exam.questions.filter((q) => bands[q.id]?.length);
  const invalid = mapped.some((q) => bands[q.id].some((b) => !validBand(b)));
  const page = sub.pages.find((p) => p.number === preview.page);

  const save = async () => {
    setBusy(true);
    setError("");
    const answers = mapped.map((q) => ({
      question_id: q.id,
      regions: bands[q.id].map((b): Region => ({
        page: b.page, x: b.x, w: b.w, y: Number(b.top) / 100,
        h: Math.round((Number(b.bottom) - Number(b.top)) * 100) / 10000,
      })),
    }));
    try {
      await api(`/submissions/${sub.id}/mapping`, "PUT", { answers });
      setDirty(false);
      setDone(true);
    } catch (e) { setError(errorText(e)); setBusy(false); }
  };

  return (
    <>
      <PageHeader title="Map questions to pages"
        crumbs={<><Link to="/">Exams</Link> / <Link to={`/exams/${sub.exam_id}`}>Papers</Link> / <Link to={`/submissions/${sub.id}`}>{sub.label}</Link> / Mapping</>}
        sub="For each question, tick the pages holding the answer. Optionally limit it to a band of the page, measured from the top. Saving runs text extraction again." />
      <div className="content">
      {sub.answers.some((a) => a.edited_text !== null) && (
        <div className="alert warn">This paper has saved draft edits. Changing a question's pages or band discards the draft for that question.</div>
      )}
      {isActive(sub) && <div className="alert">This paper is being processed. Saving may be refused until it finishes.</div>}
      {exam.questions.length === 0 && <p className="state">This exam has no questions. <Link to={`/exams/${exam.id}/questions`}>Add questions first.</Link></p>}
      <div className="mapgrid">
        <div className="stack">
          {exam.questions.map((q) => (
            <fieldset className="card" key={q.id} onFocus={() => setPreview((p) => ({ question: q.id, page: p.page }))}>
              <legend>Question {q.number} ({mark(q.max_mark)} marks)</legend>
              <p className="muted small">{q.prompt}</p>
              {sub.pages.map((p) => {
                const list = bands[q.id] ?? [];
                const band = list.find((b) => b.page === p.number);
                const set = (patch: Partial<Band>) => change(q.id, list.map((b) => (b === band ? { ...b, ...patch } : b)));
                return (
                  <div className="bandrow" key={p.id}>
                    <label className="check">
                      <input type="checkbox" checked={!!band} data-testid={`map-q${q.number}-p${p.number}`}
                        onChange={(e) => {
                          change(q.id, e.target.checked ? [...list, { page: p.number, top: "0", bottom: "100", x: 0, w: 1 }] : list.filter((b) => b !== band));
                          setPreview({ question: q.id, page: p.number });
                        }} />
                      Page {p.number}
                    </label>
                    {band && (
                      <>
                        <label>Top %<input type="number" min={0} max={100} step="any" value={band.top} aria-label={`Question ${q.number} page ${p.number} top percent`}
                          onFocus={() => setPreview({ question: q.id, page: p.number })} onChange={(e) => set({ top: e.target.value })} /></label>
                        <label>Bottom %<input type="number" min={0} max={100} step="any" value={band.bottom} aria-label={`Question ${q.number} page ${p.number} bottom percent`}
                          onFocus={() => setPreview({ question: q.id, page: p.number })} onChange={(e) => set({ bottom: e.target.value })} /></label>
                        {!validBand(band) && <span className="errtext small">Top must be below bottom, within 0–100.</span>}
                      </>
                    )}
                  </div>
                );
              })}
            </fieldset>
          ))}
        </div>
        <section className="card pad preview" aria-label="Page preview">
          <div className="rubrichead">
            <h2>Preview</h2>
            <label>Page
              <select value={preview.page} onChange={(e) => setPreview({ ...preview, page: Number(e.target.value) })}>
                {sub.pages.map((p) => <option key={p.id} value={p.number}>{p.number}</option>)}
              </select>
            </label>
          </div>
          {page ? (
            <div className="scan">
              <div className="sheet">
                <img src={`/api/pages/${page.id}/image`} alt={`Page ${page.number} preview`} />
                {(bands[preview.question] ?? []).filter((b) => b.page === page.number && validBand(b)).map((b) => (
                  <div key={b.page} className="region" style={{ left: `${b.x * 100}%`, width: `${b.w * 100}%`, top: `${b.top}%`, height: `${Number(b.bottom) - Number(b.top)}%` }} />
                ))}
              </div>
            </div>
          ) : <p className="state">No page images are available.</p>}
        </section>
      </div>
      {error && <ErrorBox message={error} />}
      {mapped.length < exam.questions.length && <p className="warntext">{exam.questions.length - mapped.length} question(s) not mapped; they will have no text or score.</p>}
      <div className="actions end">
        <Link className="button" to={`/exams/${sub.exam_id}`}>Cancel</Link>
        <button className="primary" disabled={busy || invalid || mapped.length === 0} data-testid="save-mapping" onClick={save}>
          {busy ? "Saving…" : "Save mapping and extract text"}
        </button>
      </div>
      </div>
    </>
  );
}
