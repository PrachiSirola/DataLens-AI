import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import {
  MessageSquarePlus,
  MessagesSquare,
  Database,
  Settings,
  HelpCircle,
  X,
  UserCircle,
  Lock,
} from "lucide-react";

const NAV_ITEMS = [
  { icon: MessagesSquare, label: "All Chats", path: "/", id: "chats" },
  { icon: Database, label: "Datasets", id: "datasets" },
  { icon: Settings, label: "Settings", path: "/settings", id: "settings" },
  { icon: HelpCircle, label: "Help", id: "help" },
];

export default function Sidebar({
  isOpen,
  onClose,
  activePanel,
  onTogglePanel,
  onNewChat,
}) {
  const { user, isGuest } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [helpOpen, setHelpOpen] = useState(false);

  const handleNavClick = (item) => {
    if (item.id === "datasets") {
      onTogglePanel?.("datasets");
    } else if (item.id === "help") {
      setHelpOpen(!helpOpen);
    } else if (item.path) {
      navigate(item.path);
      onClose?.(); // close mobile overlay
    }
  };

  const isActive = (item) => {
    if (item.id === "datasets") return activePanel === "datasets";
    if (item.path) return location.pathname === item.path;
    return false;
  };

  return (
    <>
      {/* Mobile backdrop */}
      <div
        className={`fixed inset-0 bg-black/30 backdrop-blur-sm z-40 lg:hidden transition-opacity duration-300 ${
          isOpen ? "opacity-100" : "opacity-0 pointer-events-none"
        }`}
        onClick={onClose}
      />

      {/* Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 w-64 sidebar-glass border-r border-emerald-100/50 flex flex-col transition-transform duration-300 ease-out lg:translate-x-0 ${
          isOpen ? "translate-x-0 animate-slide-in-left" : "-translate-x-full"
        }`}
      >
        {/* Logo + close (mobile) */}
        <div className="flex items-center justify-between px-5 py-5">
          <Link to="/" className="flex items-center gap-2.5 group" onClick={onClose}>
            <img
              src="/logo.png"
              alt="DataLensAI"
              className="h-8 w-8 transition-transform group-hover:scale-105"
            />
            <span className="text-lg font-bold text-slate-800 tracking-tight">
              DataLens<span className="text-emerald-600">AI</span>
            </span>
          </Link>
          <button
            onClick={onClose}
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* New Chat button */}
        <div className="px-4 mb-2">
          <button
            onClick={() => {
              onNewChat?.();
              onClose?.();
            }}
            className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-emerald-500 hover:bg-emerald-600 text-white text-sm font-semibold rounded-xl shadow-sm shadow-emerald-200 hover:shadow-md hover:shadow-emerald-200 transition-all duration-200 cursor-pointer"
          >
            <MessageSquarePlus className="h-4.5 w-4.5" />
            New Chat
          </button>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-3 py-2 space-y-0.5 overflow-y-auto custom-scrollbar">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = isActive(item);
            return (
              <button
                key={item.id}
                onClick={() => handleNavClick(item)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-200 cursor-pointer ${
                  active
                    ? "bg-emerald-50 text-emerald-700 shadow-sm"
                    : "text-slate-600 hover:bg-emerald-50/50 hover:text-emerald-700"
                }`}
              >
                <Icon className={`h-[18px] w-[18px] ${active ? "text-emerald-600" : ""}`} />
                {item.label}
              </button>
            );
          })}

          {/* Help dropdown */}
          {helpOpen && (
            <div className="ml-9 mt-1 space-y-1 animate-fade-in-up">
              <a
                href="https://github.com/PrachiSirola/DataLensAI"
                target="_blank"
                rel="noopener noreferrer"
                className="block px-3 py-2 text-xs text-slate-500 hover:text-emerald-600 rounded-lg hover:bg-emerald-50/50 transition-colors"
              >
                Documentation
              </a>
              <div className="px-3 py-2 text-xs text-slate-400">
                Version 1.0.0
              </div>
            </div>
          )}
        </nav>

        {/* Bottom: Guest indicator / User info */}
        <div className="px-4 py-4 border-t border-emerald-100/50">
          {isGuest ? (
            <div className="flex items-center gap-3 px-2">
              <div className="h-8 w-8 rounded-full bg-slate-100 flex items-center justify-center">
                <Lock className="h-4 w-4 text-slate-400" />
              </div>
              <div className="min-w-0">
                <p className="text-xs font-medium text-slate-600">Not logged in</p>
                <p className="text-[10px] text-slate-400 truncate">
                  Your data is session-only
                </p>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-3 px-2">
              <div className="h-8 w-8 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center text-sm font-semibold">
                {user?.name?.[0]?.toUpperCase() || "?"}
              </div>
              <div className="min-w-0">
                <p className="text-xs font-medium text-slate-700 truncate">
                  {user?.name}
                </p>
                <p className="text-[10px] text-slate-400 truncate">
                  {user?.email}
                </p>
              </div>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
