import { useState, useEffect } from "react";
import {
  ArrowLeft,
  User,
  Palette,
  Shield,
  Monitor,
  Moon,
  Sun,
  Loader2,
  ThumbsUp,
  Trash2,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { api } from "../api/client";

const SECTIONS = [
  { id: "account", label: "Account", icon: User },
  { id: "appearance", label: "Appearance", icon: Palette },
  { id: "learned", label: "Learned answers", icon: ThumbsUp },
  { id: "privacy", label: "Privacy", icon: Shield },
  { id: "about", label: "About", icon: Monitor },
];

export default function Settings() {
  const navigate = useNavigate();
  const { user, isGuest } = useAuth();
  const [activeSection, setActiveSection] = useState("account");
  const [theme, setTheme] = useState(
    () => localStorage.getItem("datalensai-theme") || "light"
  );

  /* Theme applies and persists immediately; index.html restores it on load */
  const handleThemeChange = (t) => {
    setTheme(t);
    localStorage.setItem("datalensai-theme", t);
    document.documentElement.setAttribute("data-theme", t);
  };

  return (
    <div className="h-screen flex flex-col bg-main-gradient">
      {/* Header */}
      <header className="flex items-center gap-3 px-6 py-4 border-b border-emerald-100/40 bg-white/50 backdrop-blur-sm">
        <button
          onClick={() => navigate("/")}
          className="p-2 rounded-xl text-slate-500 hover:text-emerald-600 hover:bg-emerald-50 transition-colors cursor-pointer"
        >
          <ArrowLeft className="h-5 w-5" />
        </button>
        <h1 className="text-lg font-semibold text-slate-800">Settings</h1>
      </header>

      <div className="flex-1 flex overflow-hidden">
        {/* Sidebar nav */}
        <nav className="w-56 border-r border-emerald-100/30 bg-white/40 backdrop-blur-sm p-4 space-y-1 shrink-0 hidden md:block">
          {SECTIONS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setActiveSection(id)}
              className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm transition-colors cursor-pointer ${
                activeSection === id
                  ? "bg-emerald-50 text-emerald-700 font-medium"
                  : "text-slate-600 hover:bg-emerald-50/50 hover:text-emerald-600"
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </nav>

        {/* Mobile section picker */}
        <div className="md:hidden border-b border-emerald-100/30 px-4 py-2 flex gap-2 overflow-x-auto bg-white/30">
          {SECTIONS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setActiveSection(id)}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs whitespace-nowrap transition-colors cursor-pointer ${
                activeSection === id
                  ? "bg-emerald-100 text-emerald-700 font-medium"
                  : "text-slate-500 hover:bg-emerald-50"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto custom-scrollbar p-6 md:p-10">
          <div className="max-w-2xl mx-auto space-y-8 animate-fade-in">
            {/* ---- Account ---- */}
            {activeSection === "account" && (
              <>
                <SectionHeader title="Account" desc="Manage your profile information" />

                {isGuest ? (
                  <div className="glass-card p-6 text-center">
                    <Shield className="h-10 w-10 text-emerald-300 mx-auto mb-3" />
                    <p className="text-sm text-slate-600 mb-1">
                      You're using DataLensAI as a guest.
                    </p>
                    <p className="text-xs text-slate-400">
                      Sign up to save your data and access it from anywhere.
                    </p>
                  </div>
                ) : (
                  <div className="glass-card p-6 space-y-4">
                    <InfoRow label="Name" value={user?.name || "—"} />
                    <InfoRow label="Email" value={user?.email || "—"} />
                    <InfoRow label="Role" value="User" />
                  </div>
                )}
              </>
            )}

            {/* ---- Appearance ---- */}
            {activeSection === "appearance" && (
              <>
                <SectionHeader title="Appearance" desc="Customise how DataLensAI looks" />

                <div className="glass-card p-6 space-y-6">
                  <div>
                    <label className="text-sm font-medium text-slate-700 mb-3 block">
                      Theme
                    </label>
                    <div className="flex gap-3">
                      {[
                        { id: "light", label: "Light", icon: Sun },
                        { id: "dark", label: "Dark", icon: Moon },
                      ].map(({ id, label, icon: Icon }) => (
                        <button
                          key={id}
                          onClick={() => handleThemeChange(id)}
                          className={`flex-1 flex items-center justify-center gap-2 px-4 py-3 rounded-xl border-2 text-sm transition-all cursor-pointer ${
                            theme === id
                              ? "border-emerald-400 bg-emerald-50 text-emerald-700"
                              : "border-emerald-100 text-slate-500 hover:border-emerald-200"
                          }`}
                        >
                          <Icon className="h-4 w-4" />
                          {label}
                        </button>
                      ))}
                    </div>
                    <p className="mt-2 text-xs text-slate-400">
                      Changes apply instantly and are remembered on this device.
                    </p>
                  </div>
                </div>
              </>
            )}

            {/* ---- Learned answers ---- */}
            {activeSection === "learned" && (
              <>
                <SectionHeader
                  title="Learned answers"
                  desc="Answers you marked Correct guide future SQL. Remove any that are wrong."
                />
                <LearnedAnswers />
              </>
            )}

            {/* ---- Privacy ---- */}
            {activeSection === "privacy" && (
              <>
                <SectionHeader title="Privacy" desc="Your data stays on your machine" />

                <div className="glass-card p-6 space-y-4">
                  <div className="flex items-start gap-3">
                    <div className="p-2 rounded-lg bg-emerald-100/60 shrink-0">
                      <Shield className="h-4 w-4 text-emerald-600" />
                    </div>
                    <div>
                      <p className="text-sm font-medium text-slate-700">
                        Local Processing
                      </p>
                      <p className="text-xs text-slate-500 mt-0.5">
                        All data analysis happens locally using DuckDB and Ollama.
                        Your files never leave your machine.
                      </p>
                    </div>
                  </div>

                  <div className="flex items-start gap-3">
                    <div className="p-2 rounded-lg bg-emerald-100/60 shrink-0">
                      <Monitor className="h-4 w-4 text-emerald-600" />
                    </div>
                    <div>
                      <p className="text-sm font-medium text-slate-700">
                        Session Isolation
                      </p>
                      <p className="text-xs text-slate-500 mt-0.5">
                        Each user has their own isolated workspace. Guest sessions
                        are automatically cleaned up after 7 days.
                      </p>
                    </div>
                  </div>
                </div>
              </>
            )}

            {/* ---- About ---- */}
            {activeSection === "about" && (
              <>
                <SectionHeader title="About" desc="DataLensAI info" />

                <div className="glass-card p-6 space-y-3">
                  <InfoRow label="Application" value="DataLensAI" />
                  <InfoRow label="Stack" value="FastAPI · React · DuckDB · Ollama" />
                  <InfoRow label="License" value="Private" />
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ---- Helpers ---- */

function LearnedAnswers() {
  const [examples, setExamples] = useState(null);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(null);

  useEffect(() => {
    api
      .get("/query/examples")
      .then((d) => setExamples(d.examples))
      .catch((e) => setError(e.message));
  }, []);

  const remove = async (id) => {
    setDeleting(id);
    setError("");
    try {
      await api.delete(`/query/examples/${id}`);
      setExamples((xs) => xs.filter((x) => x.id !== id));
    } catch (e) {
      setError(e.message);
    } finally {
      setDeleting(null);
    }
  };

  if (error && !examples) {
    return <div className="glass-card p-6 text-sm text-red-600">{error}</div>;
  }
  if (!examples) {
    return (
      <div className="glass-card p-6 flex justify-center">
        <Loader2 className="h-5 w-5 animate-spin text-emerald-500" />
      </div>
    );
  }
  if (!examples.length) {
    return (
      <div className="glass-card p-6 text-center text-sm text-slate-500">
        No learned answers yet. Click <strong>Correct</strong> under a chat answer to add one.
      </div>
    );
  }
  return (
    <div className="glass-card p-2 divide-y divide-emerald-50">
      {error && <p className="px-4 py-2 text-xs text-red-600">{error}</p>}
      {examples.map((ex) => (
        <div key={ex.id} className="flex items-start gap-3 px-4 py-3">
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-slate-700">{ex.question}</p>
            <code className="mt-1 block text-xs text-slate-500 break-all">{ex.sql}</code>
          </div>
          <button
            onClick={() => remove(ex.id)}
            disabled={deleting === ex.id}
            aria-label={`Remove learned answer: ${ex.question}`}
            className="p-2 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer disabled:opacity-50"
          >
            {deleting === ex.id ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Trash2 className="h-4 w-4" />
            )}
          </button>
        </div>
      ))}
    </div>
  );
}

function SectionHeader({ title, desc }) {
  return (
    <div>
      <h2 className="text-xl font-bold text-slate-800">{title}</h2>
      {desc && <p className="text-sm text-slate-500 mt-1">{desc}</p>}
    </div>
  );
}

function InfoRow({ label, value }) {
  return (
    <div className="flex items-center justify-between py-2 border-b border-emerald-50 last:border-0">
      <span className="text-sm text-slate-500">{label}</span>
      <span className="text-sm font-medium text-slate-700">{value}</span>
    </div>
  );
}
