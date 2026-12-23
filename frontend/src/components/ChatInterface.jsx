import { useState, useRef, useEffect } from "react";
import {
  Send,
  Paperclip,
  ChevronDown,
  ChevronUp,
  Download,
  ThumbsUp,
  Code,
  Loader2,
} from "lucide-react";
import RobotMascot from "./RobotMascot";
import DataTable from "./DataTable";
import QueryChart from "./QueryChart";
import { useAuth } from "../contexts/AuthContext";

const SUGGESTED_PROMPTS = [
  "Show sales trend",
  "Top 10 customers",
  "Monthly report",
];
const DOCUMENT_PROMPTS = ["Summarize this document"];

export default function ChatInterface({ datasets, onUploadComplete }) {
  const { user } = useAuth();
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);
  const fileInputRef = useRef(null);

  const hasDatasets = datasets && datasets.length > 0;
  const ready = (datasets || []).filter((d) => d.status === "ready");
  const prompts = [
    ...(ready.some((d) => d.file_type !== "pdf") ? SUGGESTED_PROMPTS : []),
    ...(ready.some((d) => d.file_type === "pdf") ? DOCUMENT_PROMPTS : []),
  ];

  /* Auto-scroll on new messages */
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  /* ---- Send message ---- */
  const sendMessage = async (text, dataset) => {
    const trimmed = (text ?? input).trim();
    if (!trimmed || loading) return;

    const userMsg = { role: "user", content: dataset ? `${trimmed} (${dataset.label})` : trimmed, question: trimmed };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch("/api/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          question: trimmed,
          dataset_ids: dataset ? [dataset.id] : null,
          history: messages
            .filter((m) => !m.status)
            .slice(-4)
            .map((m) => ({
              role: m.role,
              content: (m.question && m.role === "user" ? m.question : m.content).slice(0, 2000),
              query_type: m.queryType,
            })),
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        let detail = data?.detail;
        if (Array.isArray(detail)) detail = detail.map((e) => e.msg).join("; ");
        throw new Error(detail || `Request failed (${res.status})`);
      }

      const hasRows = Array.isArray(data.data) && data.data.length > 0;
      const botMsg = {
        role: "assistant",
        content: data.answer || "No response.",
        sql: data.sql_generated,
        question: trimmed,
        data: hasRows ? data.data : null,
        columns: hasRows ? Object.keys(data.data[0]) : null,
        chart: data.chart_config && data.chart_config.type !== "none" ? data.chart_config : null,
        datasetOptions: data.dataset_options,
        queryType: data.query_type,
        sources: data.sources,
        exportable: hasRows && !!data.sql_generated,
      };
      setMessages((prev) => [...prev, botMsg]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Error: ${err.message}`, status: true },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const handleFileClick = () => fileInputRef.current?.click();

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const formData = new FormData();
    formData.append("file", file);

    setLoading(true);
    try {
      const res = await fetch("/api/datasets/upload", {
        method: "POST",
        credentials: "include",
        body: formData,
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.detail || `Upload failed (${res.status})`);
      onUploadComplete?.();
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          status: true, // a status message, not part of the conversation
          content:
            data?.status === "processing"
              ? `Uploaded ${file.name}. I'm reading it now; the Datasets panel shows when it is ready.`
              : `Uploaded ${file.name} successfully!`,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Upload failed: ${err.message}`, status: true },
      ]);
    } finally {
      setLoading(false);
      e.target.value = "";
    }
  };

  const exportCSV = async (sql) => {
    if (!sql) return;
    try {
      const res = await fetch(`/api/query/export?sql=${encodeURIComponent(sql)}`, {
        credentials: "include",
      });
      if (!res.ok) throw new Error(`Export failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "query_result.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("CSV export failed:", err);
    }
  };

  /* ---- Empty state ---- */
  if (messages.length === 0) {
    return (
      <div className="flex flex-col h-full">
        {/* Centered welcome */}
        <div className="flex-1 flex flex-col items-center justify-center px-6 animate-fade-in">
          <RobotMascot />
          <h1 className="mt-6 text-2xl font-bold text-slate-800">
            What can I help you analyse?
          </h1>
          <p className="mt-2 text-sm text-slate-500 text-center max-w-md">
            Upload CSV, Excel or PDF files and chat with your data.
          </p>

          {/* Suggested prompts */}
          {prompts.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-6 justify-center">
              {prompts.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => sendMessage(prompt)}
                  className="px-4 py-2 rounded-full border border-emerald-200 bg-white/70 text-sm text-emerald-700 hover:bg-emerald-50 hover:border-emerald-300 transition-all cursor-pointer"
                >
                  {prompt}
                </button>
              ))}
            </div>
          )}

          {!hasDatasets && (
            <p className="mt-6 text-xs text-slate-400">
              Upload a dataset to get started — use the{" "}
              <span className="font-medium text-emerald-600">Datasets</span>{" "}
              panel in the sidebar.
            </p>
          )}
        </div>

        {/* Input bar */}
        <InputBar
          input={input}
          setInput={setInput}
          onSend={() => sendMessage()}
          onKeyDown={handleKeyDown}
          onFileClick={handleFileClick}
          loading={loading}
          inputRef={inputRef}
          fileInputRef={fileInputRef}
          onFileUpload={handleFileUpload}
        />
      </div>
    );
  }

  /* ---- Chat view ---- */
  return (
    <div className="flex flex-col h-full">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto custom-scrollbar px-4 md:px-8 py-6 space-y-4">
        {messages.map((msg, i) => (
          <ChatMessage
            key={i}
            message={msg}
            index={i}
            onExportCSV={exportCSV}
            onPickDataset={sendMessage}
            loading={loading}
          />
        ))}

        {/* Loading indicator */}
        {loading && (
          <div className="flex justify-start animate-fade-in">
            <div className="glass-card px-5 py-3 max-w-xs">
              <div className="flex items-center gap-2">
                <div className="flex gap-1">
                  <span className="dot-bounce-1 w-2 h-2 rounded-full bg-emerald-400 inline-block" />
                  <span className="dot-bounce-2 w-2 h-2 rounded-full bg-emerald-400 inline-block" />
                  <span className="dot-bounce-3 w-2 h-2 rounded-full bg-emerald-400 inline-block" />
                </div>
                <span className="text-xs text-slate-400">Analysing…</span>
              </div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <InputBar
        input={input}
        setInput={setInput}
        onSend={() => sendMessage()}
        onKeyDown={handleKeyDown}
        onFileClick={handleFileClick}
        loading={loading}
        inputRef={inputRef}
        fileInputRef={fileInputRef}
        onFileUpload={handleFileUpload}
      />
    </div>
  );
}

/* ===================== Sub-components ===================== */

function InputBar({
  input,
  setInput,
  onSend,
  onKeyDown,
  onFileClick,
  loading,
  inputRef,
  fileInputRef,
  onFileUpload,
}) {
  return (
    <div className="border-t border-emerald-100/40 bg-white/50 backdrop-blur-sm px-4 md:px-8 py-4">
      <div className="max-w-3xl mx-auto flex items-end gap-2">
        {/* Attach button */}
        <button
          onClick={onFileClick}
          className="p-2.5 rounded-xl text-slate-400 hover:text-emerald-600 hover:bg-emerald-50 transition-colors cursor-pointer shrink-0"
          title="Attach file"
        >
          <Paperclip className="h-5 w-5" />
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv,.xlsx,.xls,.pdf"
          className="hidden"
          onChange={onFileUpload}
        />

        {/* Text area */}
        <div className="flex-1 relative">
          <textarea
            ref={inputRef}
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Ask anything about your data..."
            className="w-full resize-none rounded-2xl border border-emerald-200 bg-white/80 px-4 py-3 pr-12 text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-300 focus:border-emerald-300 transition-shadow"
            style={{ maxHeight: "120px" }}
            onInput={(e) => {
              e.target.style.height = "auto";
              e.target.style.height = e.target.scrollHeight + "px";
            }}
          />
        </div>

        {/* Send button */}
        <button
          onClick={onSend}
          disabled={!input.trim() || loading}
          className="p-2.5 rounded-xl bg-emerald-500 text-white hover:bg-emerald-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors cursor-pointer shrink-0"
          title="Send"
        >
          {loading ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <Send className="h-5 w-5" />
          )}
        </button>
      </div>
    </div>
  );
}

function ChatMessage({ message, index, onExportCSV, onPickDataset, loading }) {
  const isUser = message.role === "user";
  const [sqlOpen, setSqlOpen] = useState(false);
  const [confirmed, setConfirmed] = useState(false);

  const confirmAnswer = async () => {
    setConfirmed(true);
    try {
      await fetch("/api/query/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ question: message.question, sql: message.sql }),
      });
    } catch {
      setConfirmed(false);
    }
  };

  return (
    <div
      className={`flex ${isUser ? "justify-end" : "justify-start"} animate-fade-in-up`}
      style={{ animationDelay: `${index * 40}ms` }}
    >
      <div
        className={`max-w-2xl rounded-2xl px-5 py-3 ${
          isUser
            ? "bg-emerald-500 text-white"
            : "glass-card text-slate-800"
        }`}
      >
        {/* Text content */}
        <p className="text-sm whitespace-pre-wrap leading-relaxed">
          {message.content}
        </p>

        {/* Ambiguous question: choose a dataset */}
        {message.datasetOptions?.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            {message.datasetOptions.map((option) => (
              <button
                key={option.id}
                onClick={() => onPickDataset(message.question, option)}
                disabled={loading}
                className="px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-medium hover:bg-emerald-100 transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-default"
              >
                {option.label}
              </button>
            ))}
          </div>
        )}

        {/* Document pages the answer came from */}
        {message.sources?.length > 0 && (
          <details className="mt-3 text-xs">
            <summary className="font-medium text-emerald-600 hover:text-emerald-700 cursor-pointer">
              Sources: {message.sources.length === 1 ? "page" : "pages"}{" "}
              {message.sources.map((s) => s.page).join(", ")}
            </summary>
            <ul className="mt-2 space-y-2">
              {message.sources.map((s) => (
                <li key={`${s.document}-${s.page}`} className="p-3 rounded-xl bg-emerald-50 text-slate-700">
                  <p className="font-medium">
                    {s.document ? `${s.document}, page ${s.page}` : `Page ${s.page}`}
                  </p>
                  <p className="mt-1 whitespace-pre-wrap">{s.excerpt}</p>
                </li>
              ))}
            </ul>
          </details>
        )}

        {/* SQL collapsible */}
        {message.sql && (
          <div className="mt-3">
            <button
              onClick={() => setSqlOpen(!sqlOpen)}
              className={`flex items-center gap-1.5 text-xs font-medium ${
                isUser
                  ? "text-emerald-100 hover:text-white"
                  : "text-emerald-600 hover:text-emerald-700"
              } transition-colors cursor-pointer`}
            >
              <Code className="h-3.5 w-3.5" />
              View SQL
              {sqlOpen ? (
                <ChevronUp className="h-3 w-3" />
              ) : (
                <ChevronDown className="h-3 w-3" />
              )}
            </button>
            {sqlOpen && (
              <pre className="mt-2 p-3 rounded-xl bg-slate-900 text-emerald-300 text-xs overflow-x-auto">
                <code>{message.sql}</code>
              </pre>
            )}
          </div>
        )}

        {/* Chart */}
        {message.chart && (
          <div className="mt-4 bg-white/60 rounded-xl p-3">
            <QueryChart chart={message.chart} data={message.data} />
          </div>
        )}

        {/* Data table */}
        {message.data && message.columns && (
          <div className="mt-4">
            <DataTable data={message.data} columns={message.columns} />
          </div>
        )}

        {/* Export + feedback */}
        {message.exportable && (
          <div className="mt-3 flex gap-2">
            <button
              onClick={confirmAnswer}
              disabled={confirmed}
              title="Mark this answer as correct so the model learns from it"
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-medium hover:bg-emerald-100 transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-default"
            >
              <ThumbsUp className="h-3.5 w-3.5" />
              {confirmed ? "Thanks, saved" : "Correct"}
            </button>
            <button
              onClick={() => onExportCSV(message.sql)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-medium hover:bg-emerald-100 transition-colors cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              Download CSV
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
