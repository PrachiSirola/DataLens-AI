import { useState, useRef, useEffect, useCallback } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import {
  BarChart3, Check, ArrowRight, Mail, RotateCcw,
} from "lucide-react";

const OTP_LENGTH = 6;
const COUNTDOWN_SECONDS = 300; // 5 minutes

/* ───────────────────── Left-panel illustration (same as AuthModal) ───────────────────── */
function AnalyticsIllustration() {
  return (
    <svg viewBox="0 0 280 150" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-full drop-shadow-lg">
      <rect x="16" y="8" width="210" height="128" rx="18" fill="white" fillOpacity="0.13" stroke="white" strokeOpacity="0.18" />
      <rect x="40"  y="90" width="18" height="32" rx="4" fill="white" fillOpacity="0.25" />
      <rect x="68"  y="72" width="18" height="50" rx="4" fill="white" fillOpacity="0.35" />
      <rect x="96"  y="55" width="18" height="67" rx="4" fill="white" fillOpacity="0.45" />
      <rect x="124" y="42" width="18" height="80" rx="4" fill="white" fillOpacity="0.55" />
      <rect x="152" y="58" width="18" height="64" rx="4" fill="white" fillOpacity="0.40" />
      <rect x="180" y="34" width="18" height="88" rx="4" fill="white" fillOpacity="0.65" />
      <polyline points="49,84 77,65 105,48 133,36 161,52 189,26" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="49"  cy="84" r="3"   fill="white" />
      <circle cx="133" cy="36" r="3"   fill="white" />
      <circle cx="189" cy="26" r="3.5" fill="white" />
      <rect x="216" y="18" width="52" height="26" rx="13" fill="white" fillOpacity="0.22" />
      <text x="230" y="36" fill="white" fontSize="12" fontWeight="700" fontFamily="system-ui, sans-serif">AI</text>
      <circle cx="254" cy="27" r="3" fill="#facc15" />
      <circle cx="260" cy="33" r="2" fill="#facc15" fillOpacity="0.5" />
      <rect x="204" y="68" width="64" height="42" rx="10" fill="white" fillOpacity="0.10" stroke="white" strokeOpacity="0.12" />
      <circle cx="222" cy="82" r="6" fill="white" fillOpacity="0.25" />
      <rect x="233" y="79" width="26" height="5" rx="2.5" fill="white" fillOpacity="0.20" />
      <rect x="233" y="89" width="18" height="5" rx="2.5" fill="white" fillOpacity="0.13" />
    </svg>
  );
}

/* ───────────────────── Main component ───────────────────── */
export default function VerifyOTP() {
  const location = useLocation();
  const navigate = useNavigate();
  const { verifyOTP, resendOTP } = useAuth();

  const email = location.state?.email;

  const [otp, setOtp] = useState(Array(OTP_LENGTH).fill(""));
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const [countdown, setCountdown] = useState(COUNTDOWN_SECONDS);
  const [resendCooldown, setResendCooldown] = useState(60);

  const inputRefs = useRef([]);

  /* ---- Redirect if no email ---- */
  useEffect(() => {
    if (!email) navigate("/", { replace: true });
  }, [email, navigate]);

  /* ---- Countdown timer ---- */
  useEffect(() => {
    if (countdown <= 0) return;
    const id = setInterval(() => setCountdown((p) => (p <= 1 ? 0 : p - 1)), 1000);
    return () => clearInterval(id);
  }, [countdown]);

  /* ---- Resend cooldown ---- */
  useEffect(() => {
    if (resendCooldown <= 0) return;
    const id = setInterval(() => setResendCooldown((p) => (p <= 1 ? 0 : p - 1)), 1000);
    return () => clearInterval(id);
  }, [resendCooldown]);

  const fmt = (s) => `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`;

  /* ---- Input handlers ---- */
  const handleChange = useCallback(
    (i, v) => {
      if (v && !/^\d$/.test(v)) return;
      const a = [...otp];
      a[i] = v;
      setOtp(a);
      setError("");
      if (v && i < OTP_LENGTH - 1) inputRefs.current[i + 1]?.focus();
    },
    [otp],
  );

  const handleKeyDown = useCallback(
    (i, e) => {
      if (e.key === "Backspace" && !otp[i] && i > 0) inputRefs.current[i - 1]?.focus();
      if (e.key === "ArrowLeft" && i > 0) inputRefs.current[i - 1]?.focus();
      if (e.key === "ArrowRight" && i < OTP_LENGTH - 1) inputRefs.current[i + 1]?.focus();
    },
    [otp],
  );

  const handlePaste = useCallback((e) => {
    e.preventDefault();
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, OTP_LENGTH);
    if (!pasted) return;
    const a = Array(OTP_LENGTH).fill("");
    for (let i = 0; i < pasted.length; i++) a[i] = pasted[i];
    setOtp(a);
    setError("");
    inputRefs.current[Math.min(pasted.length, OTP_LENGTH - 1)]?.focus();
  }, []);

  /* ---- Verify ---- */
  const handleVerify = async () => {
    const code = otp.join("");
    if (code.length !== OTP_LENGTH) { setError("Please enter the complete 6-digit code"); return; }
    if (countdown <= 0) { setError("Code has expired. Please request a new one."); return; }

    setLoading(true);
    setError("");
    try {
      await verifyOTP({ email, otp: code });
      setSuccess("Email verified! Redirecting…");
      setTimeout(() => navigate("/", { replace: true }), 1500);
    } catch (err) {
      setError(err.message || "Verification failed");
      setOtp(Array(OTP_LENGTH).fill(""));
      inputRefs.current[0]?.focus();
    } finally {
      setLoading(false);
    }
  };

  /* ---- Resend ---- */
  const handleResend = async () => {
    if (resendCooldown > 0) return;
    setResending(true);
    setError("");
    setSuccess("");
    try {
      await resendOTP({ email });
      setSuccess("New code sent to your email!");
      setCountdown(COUNTDOWN_SECONDS);
      setResendCooldown(60);
      setOtp(Array(OTP_LENGTH).fill(""));
      inputRefs.current[0]?.focus();
    } catch (err) {
      setError(err.message || "Failed to resend code");
    } finally {
      setResending(false);
    }
  };

  if (!email) return null;

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 p-4">
      {/* ─── modal ─── */}
      <div
        className="w-full max-w-[920px] flex overflow-hidden rounded-3xl shadow-[0_32px_64px_rgba(0,0,0,0.25)]"
        style={{ animation: "fadeUp .35s ease" }}
      >
        {/* ════════════ LEFT PANEL ════════════ */}
        <div className="hidden md:flex w-[44%] flex-col justify-between bg-gradient-to-br from-emerald-600 via-emerald-500 to-teal-400 p-8 relative overflow-hidden select-none">
          {/* Decorative */}
          <div className="absolute -top-24 -left-24 w-64 h-64 rounded-full bg-white/[0.08]" />
          <div className="absolute -bottom-20 -right-20 w-56 h-56 rounded-full bg-white/[0.08]" />
          <div className="absolute top-1/2 right-4 w-28 h-28 rounded-full bg-white/[0.04]" />

          <div className="relative z-10">
            {/* Brand */}
            <div className="flex items-center gap-2.5 mb-10">
              <div className="w-9 h-9 rounded-xl bg-white/20 backdrop-blur flex items-center justify-center">
                <BarChart3 className="w-5 h-5 text-white" />
              </div>
              <span className="text-white font-bold text-lg tracking-tight">DataLens AI</span>
            </div>

            <h2 className="text-[26px] leading-[1.2] font-bold text-white mb-3">
              Turn Your Data
              <br />
              into Answers with AI
            </h2>
            <p className="text-white/75 text-[13.5px] leading-relaxed mb-8">
              Upload, explore and get instant insights from your data — in natural language.
            </p>

            <div className="space-y-3">
              {[
                "Ask questions in plain English",
                "Get charts & insights instantly",
                "Works with CSV, Excel and more",
              ].map((t) => (
                <div key={t} className="flex items-center gap-2.5">
                  <span className="flex-shrink-0 w-[22px] h-[22px] rounded-full bg-white/20 flex items-center justify-center">
                    <Check className="w-3 h-3 text-white" strokeWidth={3} />
                  </span>
                  <span className="text-white/90 text-[13px]">{t}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="relative z-10 mt-4">
            <AnalyticsIllustration />
            <div className="flex justify-center gap-2 mt-4">
              <span className="w-2 h-2 rounded-full bg-white/40" />
              <span className="w-2 h-2 rounded-full bg-white/40" />
              <span className="w-2 h-2 rounded-full bg-white" />
            </div>
          </div>
        </div>

        {/* ════════════ RIGHT PANEL ════════════ */}
        <div className="flex-1 bg-white p-8 md:p-10 flex flex-col min-h-[540px]">
          {/* Header */}
          <div className="mb-6">
            <div className="w-14 h-14 mx-auto mb-5 rounded-2xl bg-emerald-50 flex items-center justify-center">
              <Mail className="w-7 h-7 text-emerald-600" />
            </div>
            <h3 className="text-[22px] font-bold text-gray-900 text-center mb-1">
              Verify Your Email <span>📧</span>
            </h3>
            <p className="text-sm text-gray-500 text-center">
              We sent a 6-digit code to
            </p>
            <p className="text-sm font-semibold text-emerald-600 text-center mt-1">{email}</p>
          </div>

          {/* OTP inputs */}
          <div className="flex justify-center gap-3 mb-5" onPaste={handlePaste}>
            {otp.map((d, i) => (
              <input
                key={i}
                ref={(el) => (inputRefs.current[i] = el)}
                type="text"
                inputMode="numeric"
                maxLength={1}
                value={d}
                onChange={(e) => handleChange(i, e.target.value)}
                onKeyDown={(e) => handleKeyDown(i, e)}
                className={
                  "w-12 h-14 text-center text-xl font-bold rounded-xl border-2 outline-none transition-all duration-200 " +
                  (d
                    ? "border-emerald-500 bg-emerald-50 text-emerald-700"
                    : "border-gray-200 bg-gray-50 text-gray-900") +
                  " focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20"
                }
                autoFocus={i === 0}
                disabled={loading}
              />
            ))}
          </div>

          {/* Timer */}
          <div className="text-center mb-5">
            {countdown > 0 ? (
              <p className="text-sm text-gray-500">
                Code expires in{" "}
                <span className={`font-mono font-bold ${countdown <= 60 ? "text-red-500" : "text-emerald-600"}`}>
                  {fmt(countdown)}
                </span>
              </p>
            ) : (
              <p className="text-sm text-red-500 font-medium">Code has expired</p>
            )}
          </div>

          {/* Error / Success */}
          {error && (
            <div className="mb-4 p-3 rounded-xl bg-red-50 border border-red-200">
              <p className="text-xs text-red-600 text-center">{error}</p>
            </div>
          )}
          {success && (
            <div className="mb-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200">
              <p className="text-xs text-emerald-600 text-center">{success}</p>
            </div>
          )}

          {/* Verify button */}
          <button
            onClick={handleVerify}
            disabled={loading || otp.join("").length !== OTP_LENGTH || countdown <= 0}
            className={
              "w-full py-3.5 rounded-xl font-semibold text-white text-[15px] flex items-center justify-center gap-2 transition-all duration-200 " +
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
                Verifying…
              </>
            ) : (
              <>
                Verify Email
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>

          {/* Resend */}
          <div className="mt-5 text-center">
            <p className="text-sm text-gray-500 mb-2">Didn't receive the code?</p>
            <button
              onClick={handleResend}
              disabled={resendCooldown > 0 || resending}
              className="inline-flex items-center gap-1.5 text-sm font-medium text-emerald-600 hover:text-emerald-700 disabled:text-gray-400 disabled:cursor-not-allowed transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              {resending
                ? "Sending…"
                : resendCooldown > 0
                ? `Resend in ${resendCooldown}s`
                : "Resend Code"}
            </button>
          </div>

          {/* Back link */}
          <div className="mt-4 text-center">
            <button
              onClick={() => navigate("/", { replace: true })}
              className="text-xs text-gray-400 hover:text-gray-600 transition-colors"
            >
              ← Back to home
            </button>
          </div>
        </div>
      </div>

      <style>{`
        @keyframes fadeUp {
          from { opacity: 0; transform: translateY(16px); }
          to   { opacity: 1; transform: translateY(0);    }
        }
      `}</style>
    </div>
  );
}
