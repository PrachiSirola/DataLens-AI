import { X } from "lucide-react";
import FileUpload from "./FileUpload";
import DatasetList from "./DatasetList";

/**
 * Sliding secondary panel for dataset management.
 * Appears to the right of the sidebar when "Datasets" nav is active.
 */
export default function DatasetsPanel({
  datasets,
  onUploadComplete,
  onDelete,
  onPreview,
  deletingId,
  onClose,
}) {
  return (
    <div className="w-80 border-r border-emerald-100/50 bg-white/80 backdrop-blur-md flex flex-col shrink-0 animate-slide-in-panel">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-4 border-b border-emerald-100/30">
        <h2 className="text-sm font-semibold text-slate-800">Datasets</h2>
        <button
          onClick={onClose}
          className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto custom-scrollbar px-4 py-4 space-y-5">
        <FileUpload onUploadComplete={onUploadComplete} />
        <DatasetList
          datasets={datasets}
          onDelete={onDelete}
          onPreview={onPreview}
          deletingId={deletingId}
        />
      </div>
    </div>
  );
}
