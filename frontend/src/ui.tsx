import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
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

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (ref.current && !ref.current.open) ref.current.showModal(); }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={(e) => { e.preventDefault(); onClose(); }}>
      <h2>{title}</h2>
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
      <form onSubmit={async (e) => {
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
