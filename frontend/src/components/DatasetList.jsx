import { FileSpreadsheet, FileText, Eye, Trash2, Loader2 } from "lucide-react";

export default function DatasetList({ datasets, onDelete, onPreview, deletingId }) {
  if (!datasets || datasets.length === 0) {
    return (
      <div className="text-center py-6">
        <FileSpreadsheet className="h-8 w-8 text-emerald-200 mx-auto mb-2" />
        <p className="text-xs text-slate-400">No datasets yet</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider px-1">
        Your Datasets
      </h3>

      <div className="space-y-1.5">
        {datasets.map((ds) => (
          <div
            key={ds._id || ds.id}
            className="group flex items-center gap-2.5 px-3 py-2.5 rounded-xl hover:bg-emerald-50/60 transition-colors"
          >
            {/* Icon */}
            <div className="p-1.5 rounded-lg bg-emerald-100/60 shrink-0">
              {ds.file_type === "pdf" ? (
                <FileText className="h-3.5 w-3.5 text-emerald-600" />
              ) : (
                <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />
              )}
            </div>

            {/* Info */}
            <div className="flex-1 min-w-0">
              <p
                className="text-sm text-slate-700 font-medium truncate"
                title={ds.original_filename}
              >
                {ds.original_filename}
              </p>
              {ds.sheet_names?.length > 0 && (
                <p
                  className="text-[10px] text-slate-500 truncate"
                  title={ds.sheet_names.join(", ")}
                >
                  {ds.sheet_names.length > 1 ? "Sheets" : "Sheet"}: {ds.sheet_names.join(", ")}
                </p>
              )}
              {ds.status === "processing" ? (
                <p className="text-[10px] text-emerald-600 flex items-center gap-1">
                  <Loader2 className="h-2.5 w-2.5 animate-spin" /> Reading document…
                </p>
              ) : ds.status === "error" ? (
                <p className="text-[10px] text-red-600">{ds.error_message}</p>
              ) : ds.file_type === "pdf" ? (
                <p className="text-[10px] text-slate-400">
                  {ds.page_count} {ds.page_count === 1 ? "page" : "pages"}
                  {ds.row_count != null && ` · ${ds.row_count} rows`}
                </p>
              ) : (
                <p className="text-[10px] text-slate-400">
                  {ds.row_count ?? ds.rows ?? "—"} rows · {ds.column_count ?? ds.columns ?? "—"} cols
                </p>
              )}
              {ds.notice && <p className="text-[10px] text-amber-700">{ds.notice}</p>}
            </div>

            {/* Actions */}
            <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
              {onPreview && ds.table_name && (
                <button
                  onClick={() => onPreview(ds._id || ds.id)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-emerald-600 hover:bg-emerald-100/60 transition-colors cursor-pointer"
                  title="Preview"
                >
                  <Eye className="h-3.5 w-3.5" />
                </button>
              )}
              {onDelete && (
                <button
                  onClick={() => onDelete(ds._id || ds.id)}
                  disabled={deletingId === (ds._id || ds.id)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-red-500 hover:bg-red-50 disabled:opacity-50 transition-colors cursor-pointer"
                  title="Delete"
                >
                  {deletingId === (ds._id || ds.id) ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Trash2 className="h-3.5 w-3.5" />
                  )}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
