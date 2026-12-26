import { useEffect, useState } from "react";
import { Activity, BarChart3, BookOpen, Moon, Sun } from "lucide-react";
import CheckPage from "./components/CheckPage";
import EvidencePage from "./components/EvidencePage";
import AboutPage from "./components/AboutPage";
import { FOOTER_DISCLAIMER } from "./content/copy";

function getPageFromPath(pathname) {
  if (pathname.startsWith("/evidence")) return "evidence";
  if (pathname.startsWith("/about")) return "about";
  return "check";
}

export default function App() {
  const [page, setPage] = useState(() => getPageFromPath(window.location.pathname));
  const [dark, setDark] = useState(false);
  const [useMock, setUseMock] = useState(false);
  const isDev = new URLSearchParams(window.location.search).get("dev") === "1";

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    const onPopState = () => {
      setPage(getPageFromPath(window.location.pathname));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const navItems = [
    { id: "check", path: "/", label: "Check medicines", Icon: Activity },
    { id: "evidence", path: "/evidence", label: "How well it works", Icon: BarChart3 },
    { id: "about", path: "/about", label: "About", Icon: BookOpen },
  ];

  const handleNavigate = (id, path) => {
    setPage(id);
    const targetUrl = `${path}${window.location.search}`;
    if (window.location.pathname !== path) {
      window.history.pushState({}, "", targetUrl);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900 transition-colors dark:bg-slate-950 dark:text-slate-100">
      {/* Header */}
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90 print:hidden">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 text-sm font-bold text-white shadow-sm dark:bg-teal-600">
              IC
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
                InterCheck
              </h1>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Medicine Interaction Checker for Indian Brands
              </p>
            </div>
          </div>

          <nav aria-label="Primary navigation" className="flex items-center gap-1">
            {navItems.map(({ id, path, label, Icon }) => {
              const active = page === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => handleNavigate(id, path)}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition sm:text-sm ${
                    active
                      ? "bg-teal-50 text-teal-800 dark:bg-teal-950 dark:text-teal-200"
                      : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{label}</span>
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            {isDev && (
              <button
                type="button"
                onClick={() => setUseMock((v) => !v)}
                title="Toggle between live FastAPI backend (http://localhost:8000) and mock demo fixtures"
                className={`rounded-xl border px-2.5 py-1.5 text-xs font-medium transition ${
                  useMock
                    ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                }`}
              >
                {useMock ? "Mock Data" : "Live API"}
              </button>
            )}

            <button
              type="button"
              onClick={() => setDark((d) => !d)}
              aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
              className="rounded-xl border border-slate-200 bg-white p-2 text-slate-700 transition hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        {page === "check" && <CheckPage useMock={useMock} />}
        {page === "evidence" && <EvidencePage useMock={useMock} />}
        {page === "about" && <AboutPage />}
      </main>

      {/* Calm footer on every page */}
      <footer className="border-t border-slate-200 bg-white/80 px-4 py-4 text-center text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/80 dark:text-slate-400 print:hidden">
        <p className="mx-auto max-w-4xl leading-relaxed">
          {FOOTER_DISCLAIMER}
        </p>
      </footer>
    </div>
  );
}
