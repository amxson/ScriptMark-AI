import { useState } from "react";
import { api, errorText, User } from "../api";
import { ErrorBox } from "../ui";

export default function Login({ onSignedIn }: { onSignedIn: (u: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <div className="login">
      <aside>
        <span className="logo" aria-hidden="true">SM</span>
        <h1>ScriptMark AI</h1>
        <p>Upload handwritten exam papers, read them beside the original scan, and get provisional mark suggestions against your own rubric.</p>
        <p className="small">Suggestions are never final grades. The instructor decides every mark.</p>
      </aside>
      <main>
        <form className="card" onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          try { onSignedIn(await api<User>("/auth/login", "POST", { email, password })); }
          catch (err) { setError(errorText(err)); setBusy(false); }
        }}>
          <h2>Instructor sign in</h2>
          <p className="muted">Use the account given to you.</p>
          <label>Email
            <input type="email" autoComplete="username" required value={email} data-testid="login-email" onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label>Password
            <input type="password" autoComplete="current-password" required value={password} data-testid="login-password" onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <ErrorBox message={error} />}
          <button className="primary" disabled={busy} data-testid="login-submit">{busy ? "Signing in…" : "Sign in"}</button>
        </form>
      </main>
    </div>
  );
}
