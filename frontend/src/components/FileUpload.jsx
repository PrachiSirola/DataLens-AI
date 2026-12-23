import { useState, useRef } from "react";
import { Upload, FileSpreadsheet, CheckCircle2, XCircle, Loader2 } from "lucide-react";

export default function FileUpload({ onUploadComplete }) {
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState(null); // { success, message }
  const fileInputRef = useRef(null);

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") setDragActive(true);
    else if (e.type === "dragleave") setDragActive(false);
  };

  const processFile = async (file) => {
    if (!file) return;
    setUploading(true);
    setUploadStatus(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("/api/datasets/upload", {
        method: "POST",
        credentials: "include",
        body: formData,
      });
      const data = await res.json();

      if (res.ok) {
        setUploadStatus({ success: true, message: data.status === "processing" ? `${file.name} uploaded. Reading it now…` : `${file.name} uploaded!` });
        onUploadComplete?.();
      } else {
        setUploadStatus({ success: false, message: data.detail || "Upload failed." });
      }
    } catch (err) {
      setUploadStatus({ success: false, message: err.message });
    } finally {
      setUploading(false);
      // Clear status after 4s
      setTimeout(() => setUploadStatus(null), 4000);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    processFile(file);
  };

  const handleChange = (e) => {
    const file = e.target.files?.[0];
    processFile(file);
    e.target.value = "";
  };

  return (
    <div className="space-y-3">
      <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider px-1">
        Upload Data
      </h3>

      {/* Drop zone */}
      <div
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`relative flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-5 cursor-pointer transition-all ${
          dragActive
            ? "border-emerald-400 bg-emerald-50/80 scale-[1.02]"
            : "border-emerald-200/60 bg-emerald-50/30 hover:border-emerald-300 hover:bg-emerald-50/50"
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv,.xlsx,.xls,.pdf"
          className="hidden"
          onChange={handleChange}
        />

        {uploading ? (
          <>
            <Loader2 className="h-8 w-8 text-emerald-400 animate-spin" />
            <span className="text-xs text-emerald-600 font-medium">Uploading…</span>
          </>
        ) : (
          <>
            <div className="p-2 rounded-lg bg-emerald-100/60">
              <Upload className="h-5 w-5 text-emerald-500" />
            </div>
            <div className="text-center">
              <p className="text-xs text-slate-600">
                <span className="font-medium text-emerald-600">Click to upload</span> or drag & drop
              </p>
              <p className="text-[10px] text-slate-400 mt-0.5">CSV, XLS, XLSX, PDF</p>
            </div>
          </>
        )}
      </div>

      {/* Status toast */}
      {uploadStatus && (
        <div
          className={`flex items-center gap-2 px-3 py-2 rounded-lg text-xs animate-fade-in ${
            uploadStatus.success
              ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
              : "bg-red-50 text-red-700 border border-red-200"
          }`}
        >
          {uploadStatus.success ? (
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
          ) : (
            <XCircle className="h-3.5 w-3.5 shrink-0" />
          )}
          <span className="truncate">{uploadStatus.message}</span>
        </div>
      )}
    </div>
  );
}
