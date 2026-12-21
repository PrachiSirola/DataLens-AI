import { useAuth } from "../contexts/AuthContext";
import { Loader2 } from "lucide-react";

/**
 * Accepts any valid session (guest or registered).
 * Shows a green-themed loading spinner while the auth state initialises.
 */
export default function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="h-screen flex items-center justify-center bg-main-gradient">
        <div className="flex flex-col items-center gap-3 animate-fade-in">
          <Loader2 className="h-8 w-8 text-emerald-500 animate-spin" />
          <p className="text-sm text-slate-500">Loading DataLensAI…</p>
        </div>
      </div>
    );
  }

  /* user is null only if guest creation also failed — extremely unlikely */
  if (!user) {
    return (
      <div className="h-screen flex items-center justify-center bg-main-gradient">
        <div className="glass-card px-8 py-6 text-center max-w-sm animate-fade-in">
          <p className="text-sm text-slate-600">
            Unable to start a session. Please refresh the page.
          </p>
        </div>
      </div>
    );
  }

  return children;
}
