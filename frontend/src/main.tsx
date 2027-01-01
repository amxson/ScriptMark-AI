import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, Outlet, RouterProvider, useLocation } from "react-router-dom";
import { api, ApiError, errorText, User } from "./api";
import { currentExam, ErrorBox, Loading, PageHeader, rememberExam } from "./ui";
import Login from "./pages/Login";
import ExamList from "./pages/ExamList";
import Dashboard from "./pages/Dashboard";
import Questions from "./pages/Questions";
import Review, { ReviewStart } from "./pages/Review";
import Mapping from "./pages/Mapping";
import "@fontsource-variable/inter";
import "./styles.css";

const ICONS = {
  exams: "M4 5h16M4 12h16M4 19h10",
  dashboard: "M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z",
  setup: "M9 11l3 3 8-8M4 5h9M4 12h4M4 19h16",
  upload: "M12 16V4m0 0 5 5m-5-5-5 5M4 20h16",
  review: "M3 4h8v16H3zM13 4h8v16h-8zM6 8h2M6 12h2M16 8h2M16 12h2",
  audit: "M6 3h9l4 4v14H6zM9 12h7M9 16h7",
};
const Icon = ({ name }: { name: keyof typeof ICONS }) => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={ICONS[name]} />
  </svg>
);

function Sidebar({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  const { pathname, search } = useLocation();
  const [exam, setExam] = useState(currentExam);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const update = () => setExam(currentExam());
    window.addEventListener("exam-context", update);
    update();
    return () => window.removeEventListener("exam-context", update);
  }, []);
  useEffect(() => setOpen(false), [pathname, search]);

  const uploading = search.includes("upload=1");
  const items: [keyof typeof ICONS, string, string, boolean][] = [
    ["exams", "Exams", "/", pathname === "/"],
    ["dashboard", "Exam Dashboard", exam ? `/exams/${exam}` : "/", /^\/exams\/[^/]+$/.test(pathname) && !uploading],
    ["setup", "Question & Rubric Setup", exam ? `/exams/${exam}/questions` : "/", pathname.endsWith("/questions")],
    ["upload", "Batch Upload", exam ? `/exams/${exam}?upload=1` : "/", uploading],
    ["review", "Side-by-Side Review", exam ? `/exams/${exam}/review` : "/", /^\/submissions\/|\/review$/.test(pathname)],
  ];
  const initials = user.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();

  return (
    <div className="sidebar">
      <Link to="/" className="brand"><span className="logo" aria-hidden="true">SM</span>ScriptMark AI</Link>
      <button type="button" className="menu-toggle" aria-expanded={open} aria-controls="navigation" onClick={() => setOpen(!open)}>Menu</button>
      <div id="navigation" className={`navwrap${open ? " open" : ""}`}>
        <nav className="nav" aria-label="Main">
          {items.map(([icon, label, to, active]) => (
            <Link key={label} to={to} aria-current={active ? "page" : undefined}
              title={!exam && icon !== "exams" ? "Choose an exam first" : undefined}>
              <Icon name={icon} />{label}
            </Link>
          ))}
          <span className="disabled" aria-disabled="true"><Icon name="audit" />Audit & Exports <span className="soon">Sprint 2</span></span>
        </nav>
        <div className="user">
          <span className="avatar" aria-hidden="true">{initials}</span>
          <div><strong>{user.name}</strong><small>Instructor</small></div>
          <button type="button" className="sm" data-testid="logout" onClick={onSignOut}>Sign out</button>
        </div>
      </div>
    </div>
  );
}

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
    const out = () => { rememberExam(null); setUser(null); };
    window.addEventListener("signed-out", out);
    return () => window.removeEventListener("signed-out", out);
  }, []);

  if (error) return <main className="content"><ErrorBox message={error} onRetry={check} /></main>;
  if (user === undefined) return <main className="content"><Loading /></main>;
  if (user === null) return <Login onSignedIn={(u) => { rememberExam(null); setUser(u); }} />;
  return (
    <div className="shell">
      <a className="skip" href="#content">Skip to content</a>
      <Sidebar user={user} onSignOut={async () => {
        try { await api("/auth/logout", "POST"); rememberExam(null); setUser(null); } catch (e) { alert(errorText(e)); }
      }} />
      <main className="main" id="content" tabIndex={-1}><Outlet /></main>
    </div>
  );
}

const router = createBrowserRouter([
  {
    element: <Shell />,
    children: [
      { path: "/", element: <ExamList /> },
      { path: "/exams/:examId", element: <Dashboard /> },
      { path: "/exams/:examId/questions", element: <Questions /> },
      { path: "/exams/:examId/review", element: <ReviewStart /> },
      { path: "/submissions/:submissionId", element: <Review /> },
      { path: "/submissions/:submissionId/mapping", element: <Mapping /> },
      { path: "*", element: <><PageHeader title="Page not found" /><div className="content"><Link to="/">Back to exams</Link></div></> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(<StrictMode><RouterProvider router={router} /></StrictMode>);
