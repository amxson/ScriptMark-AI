import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Answer, api, errorText, isActive, mark, SubmissionDetail } from "../api";
import { ErrorBox, Loading, useLoad, usePoll, useUnsavedGuard } from "../ui";

export default function Review() {
  const { submissionId } = useParams();
  const sub = useLoad(() => api<SubmissionDetail>(`/submissions/${submissionId}`), `s${submissionId}`);
  const busy = !!sub.data && (isActive(sub.data) || sub.data.answers.some((a) => a.score_status === "pending" && sub.data!.job_state !== "blocked" && sub.data!.job_state !== "failed"));
  usePoll(busy, sub.reload);
  if (sub.error && !sub.data) return <ErrorBox message={sub.error} onRetry={sub.reload} />;
  if (!sub.data) return <Loading />;
  return <Viewer key={sub.data.id} data={sub.data} error={sub.error} reload={sub.reload}
    replace={(a) => sub.setData((d) => ({ ...d, answers: d.answers.map((x) => (x.id === a.id ? a : x)) }))} />;
}

function Viewer({ data, error, reload, replace }: {
  data: SubmissionDetail; error?: string; reload: () => Promise<void>; replace: (a: Answer) => void;
}) {
  const [params, setParams] = useSearchParams();
  const examTitle = useLoad(() => api<{ title: string }>(`/exams/${data.exam_id}`), `exam${data.exam_id}`).data?.title;
  const answers = [...data.answers].sort((a, b) => a.question_number - b.question_number);
  const answer = answers.find((a) => String(a.question_id) === params.get("q")) ?? answers[0];
  const [pageChoice, setPage] = useState<{ answer?: number; page: number }>();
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
  const [savedId, setSavedId] = useState<number>();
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

  return (
    <>
      <p className="crumbs"><Link to="/">Exams</Link> / <Link to={`/exams/${data.exam_id}`}>{examTitle ?? "Papers"}</Link> / {data.label}</p>
      <div className="pagehead">
        <h1>{data.label}</h1>
        <div className="actions">
          {data.previous_id ? <Link className="button" to={`/submissions/${data.previous_id}`} data-testid="prev-paper">Previous paper</Link> : <button disabled>Previous paper</button>}
          {data.next_id ? <Link className="button" to={`/submissions/${data.next_id}`} data-testid="next-paper">Next paper</Link> : <button disabled>Next paper</button>}
          {!isActive(data) && data.pages.length > 0 && <Link className="button" to={`/submissions/${data.id}/mapping`}>Map questions</Link>}
        </div>
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {isActive(data) && <div className="alert" role="status">This paper is still being processed. The page updates automatically.</div>}
      {data.job_state === "failed" && <div className="alert error">Processing failed. {data.message} Retry it from the papers list.</div>}
      {data.job_state === "blocked" && <div className="alert warn">Waiting for you. {data.message}</div>}
      {data.needs_mapping && <div className="alert warn">Questions are not mapped to pages yet. <Link to={`/submissions/${data.id}/mapping`}>Map questions</Link></div>}

      {answers.length > 0 && (
        <div className="toolbar">
          <label>Question
            <select value={answer.question_id} data-testid="question-selector"
              onChange={(e) => { setActionError(""); setParams({ q: e.target.value }, { replace: true }); }}>
              {answers.map((a) => <option key={a.id} value={a.question_id}>Question {a.question_number} ({mark(a.max_mark)} marks)</option>)}
            </select>
          </label>
          <p className="muted prompt">{answer.prompt}</p>
        </div>
      )}

      <div className="split review">
        <section className="card" aria-label="Original paper">
          <div className="paneheader">
            <h2>Original scan</h2>
            {page && (
              <div className="actions">
                <button aria-label="Previous page" disabled={page.number <= 1} onClick={() => goPage(page.number - 1)}>Previous</button>
                <span>Page {page.number} of {data.pages.length}</span>
                <button aria-label="Next page" disabled={page.number >= data.pages.length} onClick={() => goPage(page.number + 1)}>Next</button>
                <button aria-label="Zoom out" disabled={zoom <= 50} onClick={() => setZoom(zoom - 25)}>−</button>
                <span>{zoom}%</span>
                <button aria-label="Zoom in" disabled={zoom >= 300} onClick={() => setZoom(zoom + 25)}>+</button>
              </div>
            )}
          </div>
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
        </section>

        <div className="stack">
          {!answer ? <section className="card"><p className="state">No answers have been extracted for this paper yet.</p></section> : (
            <>
              <section className="card" aria-label="Extracted text">
                <h2>Transcription (editable draft){page && data.pages.length > 1 ? ` · page ${page.number}` : ""}</h2>
                <p className="muted small">
                  {answer.ocr_model && `Read by ${answer.ocr_model}. `}
                  {answer.ocr_confidence !== null && `Model confidence ${Math.min(99, Math.round(answer.ocr_confidence * 100))}% (not a measure of accuracy). `}
                  Machine-read text may contain errors. Your edits are saved separately; the raw OCR output is kept.
                </p>
                {offPage && <p className="state" data-testid="no-page-text">Question {answer.question_number} has no answer on page {page?.number}.</p>}
                {perPage && pageText && !pageText.ocr && <p className="warntext">No text was found on this page.</p>}
                <textarea rows={9} hidden={offPage} aria-label="Transcription draft" data-testid="transcription" value={text}
                  disabled={answer.ocr_text === null && (isActive(data) || answer.score_status === "pending")}
                  placeholder={answer.ocr_text === null ? "No text has been extracted yet." : "No text was found. You can type the answer here."}
                  onChange={(e) => { setSavedId(undefined); setDrafts({ ...drafts, [draftKey]: e.target.value }); }} />
                <div className="actions" hidden={offPage}>
                  <button className="primary" disabled={!textDirty || !!working} data-testid="save-text"
                    onClick={() => run("save", () => api<Answer>(`/answers/${answer.id}/text`, "PUT", { text, page: perPage ? page?.number : null }))}>
                    {working === "save" ? "Saving…" : "Save draft"}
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
              </section>
              {actionError && <ErrorBox message={actionError} />}
              <Score answer={answer} textDirty={textDirty} working={working === "score"}
                onRescore={() => run("score", () => api<Answer>(`/answers/${answer.id}/rescore`, "POST"))} />
            </>
          )}
        </div>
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

function Score({ answer, textDirty, working, onRescore }: { answer: Answer; textDirty: boolean; working: boolean; onRescore: () => void }) {
  const st = answer.score_status;
  const hasScore = answer.score !== null && (st === "ready" || st === "stale");
  return (
    <section className="card" aria-label="Recommended score" data-testid="score-panel">
      <h2>AI recommendation - Provisional, not a final grade</h2>
      {hasScore ? (
        <p className={`score${st === "stale" ? " stale" : ""}`} data-testid="score">{mark(answer.score!)} / {mark(answer.max_mark)}</p>
      ) : (
        <p className="score none" data-testid="score">No score</p>
      )}
      {st === "stale" && <div className="alert warn">Out of date. {UNSCORED.stale}</div>}
      {!hasScore && st !== "stale" && <p>{UNSCORED[st]}</p>}
      {answer.score_message && <p className="muted">{answer.score_message}</p>}
      {(st !== "ready" || !hasScore) && (
        <>
          <button disabled={working || textDirty} data-testid="recalculate" onClick={onRescore}>{working ? "Calculating…" : "Recalculate"}</button>
          {textDirty && <span className="muted small"> Save the draft first.</span>}
        </>
      )}
      {hasScore && answer.evidence.length > 0 && (
        <>
          <h3>Rubric evidence{st === "stale" ? " (from the earlier calculation)" : ""}</h3>
          <ul className="evidence" data-testid="evidence">
            {answer.evidence.map((e, i) => (
              <li key={i}>
                <div className="evhead">
                  <strong>{e.criterion}</strong>
                  <span><span className={`badge ${STATUS[e.status]?.[1] ?? ""}`}>{STATUS[e.status]?.[0] ?? e.status}</span>{" "}
                    {e.awarded === null ? "—" : mark(e.awarded)} / {mark(e.weight)}</span>
                </div>
                {e.sentence && <blockquote>{e.sentence}</blockquote>}
                <div className="muted small">
                  {e.note}{e.similarity !== null && e.similarity !== undefined && ` Similarity ${e.similarity.toFixed(2)}.`}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
      {answer.score_model && <p className="muted small">Scoring method: {answer.score_model}</p>}
      {answer.history.length > 0 && (
        <details data-testid="history">
          <summary>Recommendation history ({answer.history.length})</summary>
          <ul className="history">
            {answer.history.map((h) => (
              <li key={h.id}>
                <strong>{mark(h.score)} / {mark(h.max_mark)}</strong>
                <span className={`badge ${h.current ? "ok" : "warn"}`}>
                  {h.current ? "Current" : h.changed.length ? `Outdated: ${h.changed.join(" and ")} changed` : "Superseded"}
                </span>
                <span className="muted small">{new Date(h.created_at).toLocaleString()}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
