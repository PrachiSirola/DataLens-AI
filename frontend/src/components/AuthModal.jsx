import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { passwordError, PASSWORD_HINT } from "../utils/passwordPolicy";
import {
  Mail, Lock, Eye, EyeOff, X, User,
  ArrowRight, Check, BarChart3,
} from "lucide-react";

/* ───────────────────── Left-panel illustration (inline SVG) ───────────────────── */
function AnalyticsIllustration() {
  return (
    <svg viewBox="0 0 280 150" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-full drop-shadow-lg">
      {/* Main glassmorphism card */}
      <rect x="16" y="8" width="210" height="128" rx="18" fill="white" fillOpacity="0.13" stroke="white" strokeOpacity="0.18" />
      {/* Bar chart */}
      <rect x="40"  y="90" width="18" height="32" rx="4" fill="white" fillOpacity="0.25" />
      <rect x="68"  y="72" width="18" height="50" rx="4" fill="white" fillOpacity="0.35" />
      <rect x="96"  y="55" width="18" height="67" rx="4" fill="white" fillOpacity="0.45" />
      <rect x="124" y="42" width="18" height="80" rx="4" fill="white" fillOpacity="0.55" />
      <rect x="152" y="58" width="18" height="64" rx="4" fill="white" fillOpacity="0.40" />
      <rect x="180" y="34" width="18" height="88" rx="4" fill="white" fillOpacity="0.65" />
      {/* Trend line */}
      <polyline points="49,84 77,65 105,48 133,36 161,52 189,26" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="49"  cy="84" r="3"   fill="white" />
      <circle cx="133" cy="36" r="3"   fill="white" />
      <circle cx="189" cy="26" r="3.5" fill="white" />
      {/* AI badge */}
      <rect x="216" y="18" width="52" height="26" rx="13" fill="white" fillOpacity="0.22" />
      <text x="230" y="36" fill="white" fontSize="12" fontWeight="700" fontFamily="system-ui, sans-serif">AI</text>
      <circle cx="254" cy="27" r="3" fill="#facc15" />
      <circle cx="260" cy="33" r="2" fill="#facc15" fillOpacity="0.5" />
      {/* Small floating card */}
      <rect x="204" y="68" width="64" height="42" rx="10" fill="white" fillOpacity="0.10" stroke="white" strokeOpacity="0.12" />
      <circle cx="222" cy="82" r="6" fill="white" fillOpacity="0.25" />
      <rect x="233" y="79" width="26" height="5" rx="2.5" fill="white" fillOpacity="0.20" />
      <rect x="233" y="89" width="18" height="5" rx="2.5" fill="white" fillOpacity="0.13" />
    </svg>
  );
}

/* ───────────────────── Main component ───────────────────── */
export default function AuthModal({ isOpen, onClose, initialTab = "login" }) {
  const [tab, setTab] = useState(initialTab);
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { login, register, upgrade, isGuest, forgotPassword } = useAuth();
  const [info, setInfo] = useState("");
  const navigate = useNavigate();

  if (!isOpen) return null;

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setError("");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      if (tab === "forgot") {
        const res = await forgotPassword({ email: form.email });
        setInfo(res.message);
      } else if (tab === "login") {
        await login({ email: form.email, password: form.password });
        onClose();
      } else {
        const policyError = passwordError(form.password);
        if (policyError) {
          setError(policyError);
          return;
        }
        if (isGuest) {
          await upgrade({ name: form.name, email: form.email, password: form.password });
        } else {
          await register({ name: form.name, email: form.email, password: form.password });
        }
        onClose();
        navigate("/verify", { state: { email: form.email } });
      }
    } catch (err) {
      setError(err.message || "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  const switchTab = (t) => {
    setTab(t);
    setError("");
    setInfo("");
    setForm({ name: "", email: "", password: "" });
    setShowPassword(false);
  };

  /* ---- Input field wrapper ---- */
  const inputClass =
    "w-full pl-11 pr-4 py-3 rounded-xl border border-gray-200 bg-gray-50/50 " +
    "text-gray-900 placeholder-gray-400 outline-none text-sm transition-all " +
    "focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* backdrop */}
      <div
        className="absolute inset-0 bg-black/30 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* ─── modal ─── */}
      <div
        className="relative w-full max-w-[920px] flex overflow-hidden rounded-3xl shadow-[0_32px_64px_rgba(0,0,0,0.18)]"
        style={{ animation: "scaleIn .25s ease" }}
      >
        {/* ════════════════ LEFT PANEL ════════════════ */}
        <div className="hidden md:flex w-[44%] flex-col justify-between bg-gradient-to-br from-emerald-600 via-emerald-500 to-teal-400 p-8 relative overflow-hidden select-none">
          {/* Decorative blobs */}
          <div className="absolute -top-24 -left-24 w-64 h-64 rounded-full bg-white/[0.08]" />
          <div className="absolute -bottom-20 -right-20 w-56 h-56 rounded-full bg-white/[0.08]" />
          <div className="absolute top-1/2 right-4 w-28 h-28 rounded-full bg-white/[0.04]" />

          {/* Top content */}
          <div className="relative z-10">
            {/* Brand */}
            <div className="flex items-center gap-2.5 mb-10">
              <div className="w-9 h-9 rounded-xl bg-white/20 backdrop-blur flex items-center justify-center">
                <BarChart3 className="w-5 h-5 text-white" />
              </div>
              <span className="text-white font-bold text-lg tracking-tight">DataLens AI</span>
            </div>

            {/* Heading */}
            <h2 className="text-[26px] leading-[1.2] font-bold text-white mb-3">
              Turn Your Data
              <br />
              into Answers with AI
            </h2>
            <p className="text-white/75 text-[13.5px] leading-relaxed mb-8">
              Upload, explore and get instant insights from your data — in natural language.
            </p>

            {/* Feature checks */}
            <div className="space-y-3">
              {[
                "Ask questions in plain English",
                "Get charts & insights instantly",
                "Works with CSV, Excel and more",
              ].map((text) => (
                <div key={text} className="flex items-center gap-2.5">
                  <span className="flex-shrink-0 w-[22px] h-[22px] rounded-full bg-white/20 flex items-center justify-center">
                    <Check className="w-3 h-3 text-white" strokeWidth={3} />
                  </span>
                  <span className="text-white/90 text-[13px]">{text}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Bottom illustration + dots */}
          <div className="relative z-10 mt-4">
            <AnalyticsIllustration />
            <div className="flex justify-center gap-2 mt-4">
              <span className="w-2 h-2 rounded-full bg-white" />
              <span className="w-2 h-2 rounded-full bg-white/40" />
              <span className="w-2 h-2 rounded-full bg-white/40" />
            </div>
          </div>
        </div>

        {/* ════════════════ RIGHT PANEL ════════════════ */}
        <div className="flex-1 bg-white p-8 md:p-10 flex flex-col min-h-[540px]">
          {/* Close btn */}
          <button
            onClick={onClose}
            className="absolute top-4 right-4 w-8 h-8 rounded-full flex items-center justify-center text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-all"
          >
            <X className="w-5 h-5" />
          </button>

          {/* Tabs */}
          <div className="flex bg-gray-100 rounded-2xl p-1 mb-7">
            {["login", "signup"].map((t) => (
              <button
                key={t}
                onClick={() => switchTab(t)}
                className={
                  "flex-1 py-2.5 text-sm font-semibold rounded-xl transition-all duration-200 " +
                  (tab === t
                    ? "bg-white text-emerald-600 shadow-sm"
                    : "text-gray-400 hover:text-gray-600")
                }
              >
                {t === "login" ? "Log In" : "Sign Up"}
              </button>
            ))}
          </div>

          {/* Heading */}
          <div className="mb-6">
            {tab === "forgot" ? (
              <>
                <h3 className="text-[22px] font-bold text-gray-900 mb-1">Forgot Password?</h3>
                <p className="text-sm text-gray-500">Enter your email and we'll send you a reset link</p>
              </>
            ) : tab === "login" ? (
              <>
                <h3 className="text-[22px] font-bold text-gray-900 mb-1">
                  Welcome Back <span>👋</span>
                </h3>
                <p className="text-sm text-gray-500">Log in to your DataLens AI account</p>
              </>
            ) : (
              <>
                <h3 className="text-[22px] font-bold text-gray-900 mb-1">
                  Create Account <span>✨</span>
                </h3>
                <p className="text-sm text-gray-500">Sign up and start exploring your data</p>
              </>
            )}
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} className="flex-1 flex flex-col">
            <div className="space-y-4 flex-1">
              {/* Full Name (signup) */}
              {tab === "signup" && (
                <div className="relative">
                  <User className="absolute left-4 top-1/2 -translate-y-1/2 w-[18px] h-[18px] text-gray-400 pointer-events-none" />
                  <input
                    name="name"
                    type="text"
                    placeholder="Full Name"
                    value={form.name}
                    onChange={handleChange}
                    required
                    className={inputClass}
                  />
                </div>
              )}

              {/* Email */}
              <div className="relative">
                <Mail className="absolute left-4 top-1/2 -translate-y-1/2 w-[18px] h-[18px] text-gray-400 pointer-events-none" />
                <input
                  name="email"
                  type="email"
                  placeholder="Email address"
                  value={form.email}
                  onChange={handleChange}
                  required
                  className={inputClass}
                />
              </div>

              {/* Password */}
              {tab !== "forgot" && (
              <div className="relative">
                <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-[18px] h-[18px] text-gray-400 pointer-events-none" />
                <input
                  name="password"
                  type={showPassword ? "text" : "password"}
                  placeholder="Password"
                  value={form.password}
                  onChange={handleChange}
                  required
                  className={inputClass + " !pr-12"}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition-colors"
                >
                  {showPassword
                    ? <EyeOff className="w-[18px] h-[18px]" />
                    : <Eye className="w-[18px] h-[18px]" />}
                </button>
              </div>
              )}
              {tab === "signup" && (
                <p className="-mt-2 text-xs text-gray-400">Use {PASSWORD_HINT}.</p>
              )}

              {/* Remember me / Forgot password (login only) */}
              {tab === "login" && (
                <div className="flex items-center justify-between pt-1">
                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      className="w-4 h-4 rounded border-gray-300 text-emerald-500 focus:ring-emerald-500/30 accent-emerald-500"
                    />
                    <span className="text-sm text-gray-600">Remember me</span>
                  </label>
                  <button
                    type="button"
                    onClick={() => switchTab("forgot")}
                    className="text-sm font-medium text-emerald-600 hover:text-emerald-700 transition-colors"
                  >
                    Forgot password?
                  </button>
                </div>
              )}
            </div>

            {info && (
              <div className="mt-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200">
                <p className="text-xs text-emerald-700 text-center">{info}</p>
              </div>
            )}

            {/* Error */}
            {error && (
              <div className="mt-4 p-3 rounded-xl bg-red-50 border border-red-200">
                <p className="text-xs text-red-600 text-center">{error}</p>
              </div>
            )}

            {/* Submit */}
            <button
              type="submit"
              disabled={loading}
              className={
                "mt-6 w-full py-3.5 rounded-xl font-semibold text-white text-[15px] flex items-center justify-center gap-2 transition-all duration-200 " +
                "bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 " +
                "shadow-lg shadow-emerald-500/25 hover:shadow-emerald-500/40 " +
                "disabled:opacity-50 disabled:cursor-not-allowed"
              }
            >
              {loading ? (
                <>
                  <svg className="w-5 h-5 animate-spin" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" className="opacity-25" />
                    <path fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" className="opacity-75" />
                  </svg>
                  {tab === "login" ? "Logging in…" : tab === "forgot" ? "Sending link…" : "Sending code…"}
                </>
              ) : (
                <>
                  {tab === "login" ? "Log In" : tab === "forgot" ? "Send Reset Link" : "Send Verification Code"}
                  <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
            {tab === "forgot" && (
              <button
                type="button"
                onClick={() => switchTab("login")}
                className="mt-4 text-sm text-gray-500 hover:text-gray-700 transition-colors"
              >
                ← Back to log in
              </button>
            )}
          </form>
        </div>
      </div>

      {/* keyframe (injected once) */}
      <style>{`
        @keyframes scaleIn {
          from { opacity: 0; transform: scale(.96) translateY(8px); }
          to   { opacity: 1; transform: scale(1)   translateY(0);    }
        }
      `}</style>
    </div>
  );
}
