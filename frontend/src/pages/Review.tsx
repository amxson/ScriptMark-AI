import { useEffect, useState } from "react";
import { Link, Navigate, useParams, useSearchParams } from "react-router-dom";
import { Answer, api, errorText, isActive, mark, paperRef, Submission, SubmissionDetail } from "../api";
import { ErrorBox, Loading, PageHeader, rememberExam, useLoad, usePoll, useUnsavedGuard } from "../ui";

/** Sidebar entry point: open the first paper of the exam that can be reviewed. */
export function ReviewStart() {
  const { examId } = useParams();
  const { data, error, reload } = useLoad(() => api<{ items: Submission[] }>(`/exams/${examId}/submissions`), `first${examId}`);
  const first = data?.items.find((s) => s.stage === "ready_for_review" && s.job_state === "idle") ?? data?.items.find((s) => s.page_count > 0);
  if (first) return <Navigate replace to={`/submissions/${first.id}`} />;
  return (
    <>
      <PageHeader title="Side-by-Side Review" />
      <div className="content">
        {error && <ErrorBox message={error} onRetry={reload} />}
        {!data && !error && <Loading />}
        {data && <p className="card state">There are no papers to review yet. <Link to={`/exams/${examId}?upload=1`}>Upload papers</Link></p>}
      </div>
    </>
  );
}

export default function Review() {
  const { submissionId } = useParams();
  const sub = useLoad(() => api<SubmissionDetail>(`/submissions/${submissionId}`), `s${submissionId}`);
  const busy = !!sub.data && (isActive(sub.data) || sub.data.answers.some((a) => a.score_status === "pending" && sub.data!.job_state !== "blocked" && sub.data!.job_state !== "failed"));
  usePoll(busy, sub.reload);
  const examId = sub.data?.exam_id;
  useEffect(() => { if (examId) rememberExam(examId); }, [examId]);
  if (sub.error && !sub.data) return <div className="content"><ErrorBox message={sub.error} onRetry={sub.reload} /></div>;
  if (!sub.data) return <div className="content"><Loading /></div>;
  return <Viewer key={sub.data.id} data={sub.data} error={sub.error} reload={sub.reload}
    replace={(a) => sub.setData((d) => ({ ...d, answers: d.answers.map((x) => (x.id === a.id ? a : x)) }))} />;
}

function Viewer({ data, error, reload, replace }: {
  data: SubmissionDetail; error?: string; reload: () => Promise<void>; replace: (a: Answer) => void;
}) {
  const [params, setParams] = useSearchParams();
  const exam = useLoad(() => api<{ title: string; course: string }>(`/exams/${data.exam_id}`), `exam${data.exam_id}`).data;
  const answers = [...data.answers].sort((a, b) => a.question_number - b.question_number);
  const answer = answers.find((a) => String(a.question_id) === params.get("q")) ?? answers[0];
  const [pageChoice, setPage] = useState<{ answer?: string; page: number }>();
  const [zoom, setZoom] = useState(100);
  const firstPage = answer?.regions[0]?.page ?? 1;
  const pageNo = pageChoice && pageChoice.answer === answer?.id ? pageChoice.page : firstPage;
  const page = data.pages.find((p) => p.number === pageNo) ?? data.pages[0];
  // Turning the page follows the answer: if this question is not on it, show the question that is.
  const goPage = (n: number) => {
    const onPage = (a: Answer) => a.regions.some((r) => r.page === n);
    const target = answer && !onPage(answer) ? answers.find(onPage) ?? answer : answer;
    setPage({ answer: target?.id, page: n });
    if (target && target !== answer) {
      setActionError("");
      setParams({ q: String(target.question_id) }, { replace: true });
    }
  };

  // Unsaved drafts per answer and page; absent means "show what the server has".
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const pageText = answer?.page_texts.find((p) => p.page === page?.number);
  // Old rows have no per-page text; show the whole answer for them.
  const perPage = !!answer && answer.page_texts.length > 0;
  const offPage = perPage && !pageText;
  const draftKey = `${answer?.id}:${perPage ? page?.number : "all"}`;
  const stored = !answer ? "" : perPage ? pageText?.edited ?? pageText?.ocr ?? "" : answer.edited_text ?? answer.ocr_text ?? "";
  const text = drafts[draftKey] ?? stored;
  const dirty = Object.keys(drafts).some((k) => {
    const [id, n] = k.split(":");
    const a = data.answers.find((x) => String(x.id) === id);
    const p = a?.page_texts.find((x) => String(x.page) === n);
    return !!a && drafts[k] !== (p ? p.edited ?? p.ocr : a.edited_text ?? a.ocr_text ?? "");
  });
  useUnsavedGuard(dirty);
  const textDirty = !!answer && text !== stored;
  const rawText = perPage ? pageText?.ocr : answer?.ocr_text;
  const isEdited = perPage ? pageText?.edited != null : answer?.edited_text != null;

  const [working, setWorking] = useState<"" | "save" | "score">("");
  const [actionError, setActionError] = useState("");
  const [savedId, setSavedId] = useState<string>();
  const run = async (kind: "save" | "score", fn: () => Promise<Answer>) => {
    setWorking(kind);
    setActionError("");
    try {
      const a = await fn();
      replace(a);
      if (kind === "save") {
        setDrafts(({ [draftKey]: _, ...rest }) => rest);
        setSavedId(a.id);
      }
      void reload();
    } catch (e) { setActionError(errorText(e)); }
    setWorking("");
  };

  const regions = answer?.regions.filter((r) => r.page === page?.number) ?? [];

  const confidence = answer && answer.ocr_confidence !== null ? Math.min(99, Math.round(answer.ocr_confidence * 100)) : null;

  return (
    <>
      <PageHeader
        title={`Paper ${paperRef(data.id)}${answer ? ` · Question ${answer.question_number} (Max: ${mark(answer.max_mark)} marks)` : ""}`}
        crumbs={<><Link to="/">Exams</Link> / <Link to={`/exams/${data.exam_id}`}>{exam?.title ?? "Papers"}</Link> / {data.label}</>}
        sub={`${exam ? `${exam.course} · ` : ""}Student: ${data.label}${page ? ` · Page ${page.number} of ${data.pages.length}` : ""}`}>
        {data.previous_id ? <Link className="button" to={`/submissions/${data.previous_id}`} data-testid="prev-paper">← Previous Paper</Link> : <button disabled>← Previous Paper</button>}
        {data.next_id ? <Link className="button" to={`/submissions/${data.next_id}`} data-testid="next-paper">Next Paper →</Link> : <button disabled>Next Paper →</button>}
        {!isActive(data) && data.pages.length > 0 && <Link className="button" to={`/submissions/${data.id}/mapping`}>Map Questions</Link>}
      </PageHeader>
      <div className="content">
        {error && <ErrorBox message={error} onRetry={reload} />}
        {isActive(data) && <div className="alert" role="status">This paper is still being processed. The page updates automatically.</div>}
        {data.job_state === "failed" && <div className="alert error">Processing failed. {data.message} Retry it from the dashboard.</div>}
        {data.job_state === "blocked" && <div className="alert warn">Waiting for you. {data.message}</div>}
        {data.needs_mapping && <div className="alert warn">Questions are not mapped to pages yet. <Link to={`/submissions/${data.id}/mapping`}>Map questions</Link></div>}

        {answers.length > 0 && (
          <div className="reviewbar">
            <label><span className="caps">Question</span>
              <select value={answer.question_id} data-testid="question-selector"
                onChange={(e) => { setActionError(""); setParams({ q: e.target.value }, { replace: true }); }}>
                {answers.map((a) => <option key={a.id} value={a.question_id}>Question {a.question_number} ({mark(a.max_mark)} marks)</option>)}
              </select>
            </label>
            <p>{answer.prompt}</p>
          </div>
        )}

        <div className="panes">
          <section className="card" aria-label="Original paper">
            <div className="cardhead">
              <h2>Original Handwritten Scan</h2>
              {page && (
                <div className="actions">
                  <button className="sm" aria-label="Previous page" disabled={page.number <= 1} onClick={() => goPage(page.number - 1)}>‹ Prev</button>
                  <span className="small muted">Page {page.number}/{data.pages.length}</span>
                  <button className="sm" aria-label="Next page" disabled={page.number >= data.pages.length} onClick={() => goPage(page.number + 1)}>Next ›</button>
                  <button className="sm icon" aria-label="Zoom out" disabled={zoom <= 50} onClick={() => setZoom(zoom - 25)}>−</button>
                  <span className="small muted">Zoom {zoom}%</span>
                  <button className="sm icon" aria-label="Zoom in" disabled={zoom >= 300} onClick={() => setZoom(zoom + 25)}>+</button>
                </div>
              )}
            </div>
            <div className="cardbody">
              {page?.warnings.map((w, i) => <div key={i} className="alert warn">{w.message}</div>)}
              {page ? (
                <div className="scan" tabIndex={0} aria-label="Scrollable page image">
                  <div className="sheet" style={{ width: `${zoom}%` }}>
                    <img src={`/api/pages/${page.id}/image`} alt={`Page ${page.number} of ${data.label}`} data-testid="page-image" />
                    {regions.filter((r) => r.w < 1 || r.h < 1).map((r, i) => (
                      <div key={i} className="region" style={{ left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%` }} />
                    ))}
                  </div>
                </div>
              ) : <p className="state">No page images are available yet.</p>}
            </div>
          </section>

          <section className="card" aria-label="Extracted text">
            <div className="cardhead">
              <h2>Extracted OCR Transcription{page && data.pages.length > 1 ? ` · page ${page.number}` : ""}</h2>
              {confidence !== null && <span className="pill info" title="The model's own certainty, not a measure of accuracy">Model confidence {confidence}%</span>}
            </div>
            {!answer ? <p className="state">No answers have been extracted for this paper yet.</p> : (
              <div className="cardbody" style={{ display: "flex", flexDirection: "column", flex: 1, gap: 10 }}>
                <p className="muted small" style={{ margin: 0 }}>
                  {answer.ocr_model && `Read by ${answer.ocr_model}. `}
                  Editable draft. Machine-read text may contain errors; your edits are saved separately and the raw output is kept.
                </p>
                {offPage && <p className="state" data-testid="no-page-text">Question {answer.question_number} has no answer on page {page?.number}.</p>}
                {perPage && pageText && !pageText.ocr && <p className="warntext">No text was found on this page.</p>}
                <textarea className="transcript" hidden={offPage} aria-label="Transcription draft" data-testid="transcription" value={text}
                  disabled={answer.ocr_text === null && (isActive(data) || answer.score_status === "pending")}
                  placeholder={answer.ocr_text === null ? "No text has been extracted yet." : "No text was found. You can type the answer here."}
                  onChange={(e) => { setSavedId(undefined); setDrafts({ ...drafts, [draftKey]: e.target.value }); }} />
                <div className="actions" hidden={offPage}>
                  <button className="primary" disabled={!textDirty || !!working} data-testid="save-text"
                    onClick={() => run("save", () => api<Answer>(`/answers/${answer.id}/text`, "PUT", { text, page: perPage ? page?.number : null }))}>
                    {working === "save" ? "Saving…" : "Save Draft"}
                  </button>
                  {textDirty && <span className="warntext">Unsaved changes</span>}
                  {!textDirty && savedId === answer.id && <span className="oktext" role="status">Draft saved</span>}
                </div>
                {isEdited && (
                  <details>
                    <summary>Show raw OCR output</summary>
                    <pre data-testid="raw-ocr">{rawText || "(no text extracted)"}</pre>
                  </details>
                )}
              </div>
            )}
          </section>
        </div>

        {actionError && <ErrorBox message={actionError} />}
        {answer && (
          <Score answer={answer} textDirty={textDirty} working={working === "score"}
            onRescore={() => run("score", () => api<Answer>(`/answers/${answer.id}/rescore`, "POST"))} />
        )}
      </div>
    </>
  );
}

const STATUS = { met: ["Met", "ok"], not_met: ["Not met", "bad"], unclear: ["Unclear", "warn"] } as const;
const UNSCORED = {
  pending: "A score has not been calculated yet.",
  no_text: "No answer text was found, so no score was given.",
  unavailable: "A score is not available.",
  stale: "The text or marking setup changed. Recalculate to get a current recommendation.",
  ready: "A score is not available.",
};

/** One sentence built only from what the scorer actually decided. */
function summary(answer: Answer) {
  const list = (status: string) => answer.evidence.filter((e) => e.status === status).map((e) => e.criterion.replace(/[.\s]+$/, ""));
  const [met, missed, unclear] = [list("met"), list("not_met"), list("unclear")];
  return [
    met.length && `Supports: ${met.join("; ")}.`,
    missed.length && `Not found: ${missed.join("; ")}.`,
    unclear.length && `Unclear, check by hand: ${unclear.join("; ")}.`,
  ].filter(Boolean).join(" ");
}

function Score({ answer, textDirty, working, onRescore }: { answer: Answer; textDirty: boolean; working: boolean; onRescore: () => void }) {
  const st = answer.score_status;
  const hasScore = answer.score !== null && (st === "ready" || st === "stale");
  return (
    <section aria-label="Recommended score" data-testid="score-panel">
      <div className="card recommend">
        <div>
          <div className="scoreline">
            <span className="caps">AI recommendation:</span>
            {hasScore
              ? <p className={`score${st === "stale" ? " stale" : ""}`} data-testid="score">{mark(answer.score!)} / {mark(answer.max_mark)}</p>
              : <p className="score none" data-testid="score">No score</p>}
            <span className="pill warn">Provisional — Not a Final Grade</span>
          </div>
          {st === "stale" && <div className="alert warn">Out of date. {UNSCORED.stale}</div>}
          {!hasScore && st !== "stale" && <p>{UNSCORED[st]}</p>}
          {answer.score_message && <p className="muted">{answer.score_message}</p>}
          {hasScore && answer.evidence.length > 0 && <p className="muted">{summary(answer)}</p>}
          {(st !== "ready" || !hasScore) && (
            <div className="actions">
              <button disabled={working || textDirty} data-testid="recalculate" onClick={onRescore}>{working ? "Calculating…" : "Recalculate"}</button>
              {textDirty && <span className="muted small">Save the draft first.</span>}
            </div>
          )}
        </div>
        {hasScore && answer.evidence.length > 0 && (
          <ul className={`bars${st === "stale" ? " stale" : ""}`} aria-label="Marks awarded per criterion">
            {answer.evidence.map((e, i) => {
              const label = `${e.criterion} (${e.awarded === null ? "—" : mark(e.awarded)}/${mark(e.weight)})`;
              return (
                <li key={i} className={e.awarded === 0 ? "none" : ""}>
                  <span>{label}</span>
                  <span className="bar" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={e.weight} aria-valuenow={e.awarded ?? 0}>
                    <i style={{ width: `${e.weight ? ((e.awarded ?? 0) / e.weight) * 100 : 0}%` }} />
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      <div className="card pad">
        {hasScore && answer.evidence.length > 0 ? (
          <details open>
            <summary>Rubric evidence{st === "stale" ? " (from the earlier calculation)" : ""}</summary>
            <ul className="evidence" data-testid="evidence">
              {answer.evidence.map((e, i) => (
                <li key={i}>
                  <div className="evhead">
                    <strong>{e.criterion}</strong>
                    <span><span className={`pill ${STATUS[e.status]?.[1] ?? ""}`}>{STATUS[e.status]?.[0] ?? e.status}</span>{" "}
                      {e.awarded === null ? "—" : mark(e.awarded)} / {mark(e.weight)}</span>
                  </div>
                  {e.sentence && <blockquote>{e.sentence}</blockquote>}
                  <div className="muted small">
                    {e.note}{e.similarity !== null && e.similarity !== undefined && ` Similarity ${e.similarity.toFixed(2)}.`}
                  </div>
                </li>
              ))}
            </ul>
          </details>
        ) : <span className="muted">No rubric evidence yet.</span>}
        {answer.score_model && <p className="muted small">Scoring method: {answer.score_model}</p>}
        {answer.history.length > 0 && (
          <details data-testid="history">
            <summary>Recommendation history ({answer.history.length})</summary>
            <ul className="history">
              {answer.history.map((h) => (
                <li key={h.id}>
                  <strong>{mark(h.score)} / {mark(h.max_mark)}</strong>
                  <span className={`pill ${h.current ? "ok" : "warn"}`}>
                    {h.current ? "Current" : h.changed.length ? `Outdated: ${h.changed.join(" and ")} changed` : "Superseded"}
                  </span>
                  <span className="muted small">{new Date(h.created_at).toLocaleString()}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </section>
  );
}
