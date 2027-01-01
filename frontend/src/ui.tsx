import { ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useBlocker } from "react-router-dom";
import { errorText } from "./api";

/** Loads data; `reload` refreshes without clearing what is already shown. */
export function useLoad<T>(fn: () => Promise<T>, key: string) {
  const [state, setState] = useState<{ key: string; data?: T; error?: string }>({ key });
  const current = useRef(key);
  current.current = key;
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const seq = useRef(0);
  const reload = useCallback(async () => {
    const mine = ++seq.current;
    const k = current.current;
    try {
      const data = await fnRef.current();
      if (mine === seq.current) setState({ key: k, data });
    } catch (e) {
      if (mine === seq.current) setState((s) => ({ key: k, data: s.key === k ? s.data : undefined, error: errorText(e) }));
    }
  }, []);
  useEffect(() => { void reload(); }, [key, reload]);
  const setData = useCallback((update: (d: T) => T) => {
    seq.current++; // discard responses requested before this change
    setState((s) => (s.data === undefined ? s : { ...s, data: update(s.data) }));
  }, []);
  const fresh = state.key === key;
  return { data: fresh ? state.data : undefined, error: fresh ? state.error : undefined, reload, setData };
}

export function usePoll(active: boolean, reload: () => Promise<void>) {
  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let timer: number;
    const tick = async () => {
      await reload();
      if (!stopped) timer = window.setTimeout(tick, 3000);
    };
    timer = window.setTimeout(tick, 3000);
    return () => { stopped = true; clearTimeout(timer); };
  }, [active, reload]);
}

export const Loading = ({ label = "Loading…" }) => <p className="state" role="status">{label}</p>;

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="alert error" role="alert">
      <span>{message}</span>
      {onRetry && <button type="button" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Modal({ title, sub, onClose, children }: { title: string; sub?: ReactNode; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  // A layout effect, so close() runs while the dialog is still in the page and focus goes back to the opener.
  useLayoutEffect(() => {
    const dialog = ref.current!;
    if (!dialog.open) dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={(e) => { e.preventDefault(); onClose(); }}>
      <div className="modalhead">
        <div><h2>{title}</h2>{sub && <p>{sub}</p>}</div>
        <button type="button" className="icon" aria-label="Close dialog" onClick={onClose}>✕</button>
      </div>
      {children}
    </dialog>
  );
}

export function ConfirmDialog({ title, children, confirmLabel, disabled, onConfirm, onClose }: {
  title: string; children: ReactNode; confirmLabel: string; disabled?: boolean;
  onConfirm: () => Promise<unknown>; onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Modal title={title} onClose={onClose}>
      <form className="modalbody" onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        try { await onConfirm(); onClose(); } catch (err) { setError(errorText(err)); setBusy(false); }
      }}>
        {children}
        {error && <ErrorBox message={error} />}
        <div className="actions end">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="danger" disabled={busy || disabled} data-testid="confirm-button">{confirmLabel}</button>
        </div>
      </form>
    </Modal>
  );
}

/** Warn before leaving with unsaved changes (in-app navigation and tab close). */
export function useUnsavedGuard(dirty: boolean) {
  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname);
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    if (window.confirm("You have unsaved changes. Leave without saving?")) blocker.proceed();
    else blocker.reset();
  }, [blocker]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
}

/** Which exam the sidebar links point at. */
const EXAM_KEY = "sm-exam";
export const currentExam = () => sessionStorage.getItem(EXAM_KEY);
export function rememberExam(id: string | number | null) {
  if (id === null) sessionStorage.removeItem(EXAM_KEY);
  else sessionStorage.setItem(EXAM_KEY, String(id));
  window.dispatchEvent(new Event("exam-context"));
}

export function PageHeader({ title, sub, crumbs, children }: { title: ReactNode; sub?: ReactNode; crumbs?: ReactNode; children?: ReactNode }) {
  return (
    <header className="pagebar">
      <div>
        {crumbs && <p className="crumbs">{crumbs}</p>}
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      {children && <div className="actions">{children}</div>}
    </header>
  );
}

export function ago(iso: string) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  const [n, unit] = s < 3600 ? [s / 60, "min"] : s < 86400 ? [s / 3600, "hour"] : [s / 86400, "day"];
  const whole = Math.floor(n);
  return `${whole} ${unit}${whole === 1 ? "" : "s"} ago`;
}
