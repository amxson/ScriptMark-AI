import { useState } from "react";
import { api, errorText, User } from "../api";
import { ErrorBox } from "../ui";

export default function Login({ onSignedIn }: { onSignedIn: (u: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <main className="login">
      <form className="card" onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        try { onSignedIn(await api<User>("/auth/login", "POST", { email, password })); }
        catch (err) { setError(errorText(err)); setBusy(false); }
      }}>
        <h1>ScriptMark AI</h1>
        <p className="muted">Instructor sign in</p>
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
  );
}
