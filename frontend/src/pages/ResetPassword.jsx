import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { Lock, Eye, EyeOff, ArrowRight, BarChart3 } from "lucide-react";

import { passwordError, PASSWORD_HINT } from "../utils/passwordPolicy";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const navigate = useNavigate();
  const { resetPassword } = useAuth();

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    const policyError = passwordError(password);
    if (policyError) return setError(policyError);
    if (password !== confirm) return setError("Passwords do not match");

    setLoading(true);
    try {
      await resetPassword({ token, password, confirmPassword: confirm });
      setSuccess("Password reset! Redirecting to login…");
      setTimeout(() => navigate("/", { replace: true, state: { openLogin: true } }), 1500);
    } catch (err) {
      setError(err.message || "Reset failed");
    } finally {
      setLoading(false);
    }
  };

  const inputClass =
    "w-full pl-11 pr-12 py-3 rounded-xl border border-gray-200 bg-gray-50/50 text-gray-900 " +
    "placeholder-gray-400 outline-none text-sm transition-all focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20";

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 p-4">
      <div className="w-full max-w-[440px] bg-white rounded-3xl shadow-2xl p-8 md:p-10">
        <div className="w-14 h-14 mx-auto mb-5 rounded-2xl bg-emerald-50 flex items-center justify-center">
          <BarChart3 className="w-7 h-7 text-emerald-600" />
        </div>
        <h3 className="text-[22px] font-bold text-gray-900 text-center mb-1">Set a New Password</h3>
        <p className="text-sm text-gray-500 text-center mb-6">Use {PASSWORD_HINT}. It must differ from your last 3 passwords.</p>

        {!token ? (
          <p className="text-sm text-red-600 text-center">
            This reset link is invalid. Please request a new one from the login screen.
          </p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            {[
              ["New password", password, setPassword],
              ["Confirm password", confirm, setConfirm],
            ].map(([label, value, set]) => (
              <div className="relative" key={label}>
                <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-[18px] h-[18px] text-gray-400 pointer-events-none" />
                <input
                  type={show ? "text" : "password"}
                  placeholder={label}
                  value={value}
                  onChange={(e) => { set(e.target.value); setError(""); }}
                  required
                  autoComplete="new-password"
                  className={inputClass}
                />
              </div>
            ))}
            <button
              type="button"
              onClick={() => setShow(!show)}
              className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-700"
            >
              {show ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              {show ? "Hide" : "Show"} passwords
            </button>

            {error && (
              <div className="p-3 rounded-xl bg-red-50 border border-red-200">
                <p className="text-xs text-red-600 text-center">{error}</p>
              </div>
            )}
            {success && (
              <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
                <p className="text-xs text-emerald-700 text-center">{success}</p>
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !!success}
              className="w-full py-3.5 rounded-xl font-semibold text-white text-[15px] flex items-center justify-center gap-2 bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 shadow-lg shadow-emerald-500/25 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
            >
              {loading ? "Resetting…" : "Reset Password"}
              {!loading && <ArrowRight className="w-4 h-4" />}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
