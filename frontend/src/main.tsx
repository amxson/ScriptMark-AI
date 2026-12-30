import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, Outlet, RouterProvider } from "react-router-dom";
import { api, ApiError, errorText, User } from "./api";
import { ErrorBox, Loading } from "./ui";
import Login from "./pages/Login";
import ExamList from "./pages/ExamList";
import Dashboard from "./pages/Dashboard";
import Questions from "./pages/Questions";
import Review from "./pages/Review";
import Mapping from "./pages/Mapping";
import "./styles.css";

function Shell() {
  const [user, setUser] = useState<User | null>();
  const [error, setError] = useState("");

  const check = () => {
    setError("");
    api<User>("/auth/me").then(setUser).catch((e) => {
      if (e instanceof ApiError && e.status === 401) setUser(null);
      else setError(errorText(e));
    });
  };
  useEffect(() => {
    check();
    const out = () => setUser(null);
    window.addEventListener("signed-out", out);
    return () => window.removeEventListener("signed-out", out);
  }, []);

  if (error) return <main><ErrorBox message={error} onRetry={check} /></main>;
  if (user === undefined) return <main><Loading /></main>;
  if (user === null) return <Login onSignedIn={setUser} />;
  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">ScriptMark AI</Link>
        <span className="muted">{user.name}</span>
        <button type="button" data-testid="logout" onClick={async () => {
          try { await api("/auth/logout", "POST"); setUser(null); } catch (e) { alert(errorText(e)); }
        }}>Sign out</button>
      </header>
      <main><Outlet /></main>
    </>
  );
}

const router = createBrowserRouter([
  {
    element: <Shell />,
    children: [
      { path: "/", element: <ExamList /> },
      { path: "/exams/:examId", element: <Dashboard /> },
      { path: "/exams/:examId/questions", element: <Questions /> },
      { path: "/submissions/:submissionId", element: <Review /> },
      { path: "/submissions/:submissionId/mapping", element: <Mapping /> },
      { path: "*", element: <p>Page not found. <Link to="/">Back to exams</Link></p> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(<StrictMode><RouterProvider router={router} /></StrictMode>);
