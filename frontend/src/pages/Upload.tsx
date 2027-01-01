import { useRef, useState } from "react";
import { api, errorText, paperRef, Submission, UploadReport } from "../api";
import { ErrorBox, Modal } from "../ui";

const MAX_BYTES = 20 * 1024 * 1024;
const MAX_BATCH = 50;

type Status = "checking" | "ready" | "excluded" | "duplicate" | "accepted" | "failed";
interface Item { key: number; file: File; status: Status; note: string; hash?: string }
const LABEL: Record<Status, [string, string]> = {
  checking: ["Checking…", "info"], ready: ["Valid · Ready", "ok"], excluded: ["Excluded", "bad"],
  duplicate: ["Duplicate", "warn"], accepted: ["Accepted", "ok"], failed: ["Failed", "bad"],
};
let itemKey = 0;

const size = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

/** The same checks the server makes on arrival, so problems show before uploading. */
async function check(file: File): Promise<{ status: Status; note: string; hash?: string }> {
  const ext = file.name.includes(".") ? file.name.slice(file.name.lastIndexOf(".")).toLowerCase() : "";
  if (!/^\.(pdf|jpe?g|png)$/.test(ext)) return { status: "excluded", note: `Unsupported file type (${ext || "none"}). Only PDF, JPG and PNG.` };
  if (file.size === 0) return { status: "excluded", note: "The file is empty." };
  if (file.size > MAX_BYTES) return { status: "excluded", note: "The file is larger than 20 MB." };
  const head = new Uint8Array(await file.slice(0, 5).arrayBuffer());
  const magic = String.fromCharCode(...head);
  if (!(magic === "%PDF-" || magic.startsWith("\x89PNG") || magic.startsWith("\xff\xd8\xff")))
    return { status: "excluded", note: "The content is not a PDF, JPG or PNG." };
  let hash: string | undefined;
  if (crypto.subtle) {
    const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    hash = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
  }
  return { status: "ready", note: "Format check passed", hash };
}

export function UploadDialog({ examId, examTitle, onClose, onUploaded }: {
  examId: string; examTitle: string; onClose: () => void; onUploaded: () => Promise<void>;
}) {
  const [items, setItems] = useState<Item[]>([]);
  const [report, setReport] = useState<UploadReport>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  // Worked out on every render, so it does not matter which file finished checking first.
  const shown = items.map((i) => i.status === "ready" && i.hash && items.some((o) => o.key < i.key && o.hash === i.hash)
    ? { ...i, status: "duplicate" as Status, note: "Same content as another selected file" } : i);
  const ready = shown.filter((i) => i.status === "ready");
  const excluded = shown.filter((i) => i.status === "excluded" || i.status === "duplicate").length;

  const add = (list: FileList | null) => {
    if (!list || !list.length) return;
    const incoming: Item[] = Array.from(list).map((file) => ({ key: ++itemKey, file, status: "checking", note: "" }));
    setReport(undefined);
    setError("");
    setItems((old) => [...old.filter((i) => i.status === "ready" || i.status === "checking"), ...incoming]);
    for (const item of incoming) {
      void check(item.file)
        .catch(() => ({ status: "excluded" as Status, note: "The file cannot be read.", hash: undefined }))
        .then((result) => setItems((all) => all.map((o) => (o.key === item.key ? { ...o, ...result } : o))));
    }
  };

  const send = async () => {
    setBusy(true);
    setError("");
    const sent = ready.slice(0, MAX_BATCH);
    const body = new FormData();
    sent.forEach((i) => body.append("files", i.file));
    try {
      const result = await api<UploadReport>(`/exams/${examId}/submissions`, "POST", body);
      // The server answers per file name; take each answer once so repeated names stay matched.
      const accepted = [...result.accepted], duplicates = [...result.duplicates], rejected = [...result.rejected];
      const take = <T extends { filename: string }>(list: T[], name: string) => {
        const at = list.findIndex((r) => r.filename === name);
        return at < 0 ? undefined : list.splice(at, 1)[0];
      };
      const outcome = new Map<number, { status: Status; note: string }>();
      for (const item of sent) {
        const bad = take(rejected, item.file.name);
        const dup = bad ? undefined : take(duplicates, item.file.name);
        const ok = bad || dup ? undefined : take(accepted, item.file.name);
        outcome.set(item.key, bad ? { status: "failed", note: bad.reason }
          : dup ? { status: "duplicate", note: "Already uploaded to this exam. Not added again." }
          : ok ? { status: "accepted", note: `${ok.page_count} page${ok.page_count === 1 ? "" : "s"} · queued for quality check` }
          : { status: "failed", note: "The server did not report this file." });
      }
      setItems(shown.map((i) => ({ ...i, ...outcome.get(i.key), hash: undefined })));
      setReport(result);
      await onUploaded();
    } catch (e) { setError(errorText(e)); }
    setBusy(false);
  };

  return (
    <Modal title="Batch Upload Handwritten Papers" onClose={onClose}
      sub={<>Target exam: <strong>{examTitle}</strong> · Supported: PDF, JPG, PNG</>}>
      <div className="modalbody">
        <div className={`dropzone${over ? " over" : ""}`} data-testid="dropzone"
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); if (!busy) add(e.dataTransfer.files); }}>
          <strong>Drag & drop scanned answer sheets here</strong>
          or click <button type="button" className="link" disabled={busy} onClick={() => input.current?.click()}>Choose Files</button>
          <div className="small">One file per student · up to 25 pages and 20 MB each · {MAX_BATCH} files per batch</div>
          <input ref={input} type="file" multiple hidden accept=".pdf,.jpg,.jpeg,.png" data-testid="file-input"
            onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
        </div>
        {items.length > 0 && (
          <ul className="filelist" data-testid="file-list">
            {shown.map((i) => (
              <li key={i.key} className={i.status === "excluded" || i.status === "failed" ? "bad" : i.status === "duplicate" ? "warn" : ""}>
                <div><strong>{i.file.name}</strong><div className="small">{size(i.file.size)}{i.note && ` · ${i.note}`}</div></div>
                <div className="rowactions">
                  <span className={`pill ${LABEL[i.status][1]}`}>{LABEL[i.status][0]}</span>
                  {!report && <button type="button" className="sm icon" disabled={busy} aria-label={`Remove ${i.file.name}`}
                    onClick={() => setItems(items.filter((o) => o.key !== i.key))}>✕</button>}
                </div>
              </li>
            ))}
          </ul>
        )}
        {error && <ErrorBox message={`Upload failed. ${error}`} />}
        {report && (
          <p role="status" data-testid="upload-report">
            <strong>Upload result:</strong> {report.accepted.length} accepted, {report.duplicates.length} duplicate, {report.rejected.length} failed.
          </p>
        )}
      </div>
      <div className="modalfoot">
        <span data-testid="upload-summary">{report ? "Processing continues in the background." : <><strong>{ready.length} valid</strong> · {excluded} excluded</>}</span>
        <div className="actions">
          <button type="button" onClick={onClose} data-testid="upload-close">{report ? "Done" : "Cancel"}</button>
          {!report && (
            <button type="button" className="primary" disabled={busy || ready.length === 0 || items.some((i) => i.status === "checking")}
              data-testid="upload-submit" onClick={send}>
              {busy ? "Uploading…" : `Upload ${Math.min(ready.length, MAX_BATCH) || ""} Valid Paper${ready.length === 1 ? "" : "s"}`}
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}

export function ReplaceDialog({ paper, onClose, onReplaced }: { paper: Submission; onClose: () => void; onReplaced: () => Promise<void> }) {
  const [file, setFile] = useState<File>();
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Modal title="Replace scan" onClose={onClose} sub={<>Paper {paperRef(paper.id)} · {paper.label}</>}>
      <form className="modalbody" onSubmit={async (e) => {
        e.preventDefault();
        if (!file) return;
        setBusy(true);
        setError("");
        const body = new FormData();
        body.append("file", file);
        try { await api(`/submissions/${paper.id}/replace`, "POST", body); await onReplaced(); onClose(); }
        catch (err) { setError(errorText(err)); setBusy(false); }
      }}>
        {paper.warnings.map((w, i) => <div key={i} className="alert warn">{w.page ? `Page ${w.page}: ` : ""}{w.message}</div>)}
        <label>New scan (PDF, JPG or PNG)
          <input type="file" accept=".pdf,.jpg,.jpeg,.png" data-testid="replace-input" onChange={async (e) => {
            const chosen = e.target.files?.[0];
            setFile(undefined);
            setProblem("");
            setError("");
            if (!chosen) return;
            const result = await check(chosen);
            if (result.status === "ready") setFile(chosen); else setProblem(result.note);
          }} />
        </label>
        <p className="muted small">The paper keeps its ID and student reference, so no second submission is created. Its old scan, extracted text, edits and scores are discarded.</p>
        {problem && <p className="errtext">{problem}</p>}
        {error && <ErrorBox message={error} />}
        <div className="actions end">
          <button type="button" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={!file || busy} data-testid="replace-submit">{busy ? "Replacing…" : "Replace Scan"}</button>
        </div>
      </form>
    </Modal>
  );
}
