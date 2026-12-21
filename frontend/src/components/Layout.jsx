import { useState, useCallback } from "react";
import { useLocation } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { LogIn, UserPlus, Menu, LogOut } from "lucide-react";
import Sidebar from "./Sidebar";
import AuthModal from "./AuthModal";
import DatasetsPanel from "./DatasetsPanel";

export default function Layout({ children, datasets, onUploadComplete, onDeleteDataset, deletingId, onPreview, onNewChat }) {
  const { user, isGuest, logout } = useAuth();
  const location = useLocation();
  // After a password reset, /reset-password redirects here asking for the login modal.
  const [authModal, setAuthModal] = useState(location.state?.openLogin ? "login" : null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activePanel, setActivePanel] = useState(null); // null | "datasets"

  const [confirmLogout, setConfirmLogout] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  const handleLogout = useCallback(async () => {
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      setLoggingOut(false);
      setConfirmLogout(false);
    }
  }, [logout]);

  const togglePanel = useCallback((panel) => {
    setActivePanel((prev) => (prev === panel ? null : panel));
  }, []);

  return (
    <div className="h-screen flex bg-main-gradient overflow-hidden">
      {/* Sidebar */}
      <Sidebar
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        activePanel={activePanel}
        onTogglePanel={togglePanel}
        onNewChat={onNewChat}
      />

      {/* Datasets panel (slides out beside sidebar) */}
      {activePanel === "datasets" && (
        <DatasetsPanel
          datasets={datasets}
          onUploadComplete={onUploadComplete}
          onDelete={onDeleteDataset}
          onPreview={onPreview}
          deletingId={deletingId}
          onClose={() => setActivePanel(null)}
        />
      )}

      {/* Main content area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top bar */}
        <header className="flex items-center justify-between px-4 sm:px-6 py-3 shrink-0">
          {/* Mobile hamburger */}
          <button
            onClick={() => setSidebarOpen(true)}
            className="lg:hidden p-2 rounded-xl text-slate-500 hover:text-slate-700 hover:bg-white/60 transition-colors cursor-pointer"
          >
            <Menu className="h-5 w-5" />
          </button>

          {/* Spacer */}
          <div className="flex-1" />

          {/* Auth buttons */}
          <div className="flex items-center gap-2">
            {isGuest ? (
              <>
                <button
                  onClick={() => setAuthModal("login")}
                  className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-emerald-700 border-2 border-emerald-300 rounded-xl hover:bg-emerald-50 hover:border-emerald-400 transition-all duration-200 cursor-pointer"
                >
                  <LogIn className="h-4 w-4" />
                  Log In
                </button>
                <button
                  onClick={() => setAuthModal("signup")}
                  className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-emerald-500 hover:bg-emerald-600 rounded-xl shadow-sm shadow-emerald-200 hover:shadow-md transition-all duration-200 cursor-pointer"
                >
                  <UserPlus className="h-4 w-4" />
                  Sign Up
                </button>
              </>
            ) : (
              <button
                onClick={() => setConfirmLogout(true)}
                className="flex items-center gap-1.5 px-3 py-2 text-sm text-slate-500 hover:text-red-500 rounded-xl hover:bg-white/60 transition-all duration-200 cursor-pointer"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden sm:inline">Logout</span>
              </button>
            )}
          </div>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-hidden">
          {children}
        </main>
      </div>

      {/* Logout confirmation */}
      {confirmLogout && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 backdrop-blur-sm p-4 animate-fade-in"
          onClick={() => !loggingOut && setConfirmLogout(false)}
          onKeyDown={(e) => e.key === "Escape" && !loggingOut && setConfirmLogout(false)}
        >
          <div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="logout-title"
            aria-describedby="logout-desc"
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl animate-scale-in"
          >
            <div className="w-11 h-11 mb-4 rounded-xl bg-red-50 flex items-center justify-center">
              <LogOut className="h-5 w-5 text-red-500" />
            </div>
            <h2 id="logout-title" className="text-lg font-semibold text-slate-800">
              Log out?
            </h2>
            <p id="logout-desc" className="mt-1 text-sm text-slate-500">
              Are you sure you want to log out?
            </p>
            <div className="mt-6 flex justify-end gap-2">
              <button
                autoFocus
                onClick={() => setConfirmLogout(false)}
                disabled={loggingOut}
                className="px-4 py-2 rounded-xl text-sm font-medium text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleLogout}
                disabled={loggingOut}
                className="px-4 py-2 rounded-xl text-sm font-medium text-white bg-red-500 hover:bg-red-600 transition-colors cursor-pointer disabled:opacity-60"
              >
                {loggingOut ? "Logging out…" : "Log out"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Auth modal */}
      {authModal && (
        <AuthModal
          isOpen={true}
          initialTab={authModal}
          onClose={() => setAuthModal(null)}
        />
      )}
    </div>
  );
}
