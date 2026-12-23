import { useState, useEffect, useCallback } from "react";
import Layout from "../components/Layout";
import ChatInterface from "../components/ChatInterface";
import DataTable from "../components/DataTable";

export default function Dashboard() {
  const [datasets, setDatasets] = useState([]);
  const [deletingId, setDeletingId] = useState(null);
  const [previewData, setPreviewData] = useState(null);

  /* ---- Load datasets ---- */
  const fetchDatasets = useCallback(async () => {
    try {
      const res = await fetch("/api/datasets", { credentials: "include" });
      if (res.ok) {
        const data = await res.json();
        setDatasets(data.datasets || []);
      }
    } catch (err) {
      console.error("Failed to fetch datasets:", err);
    }
  }, []);

  useEffect(() => {
    fetchDatasets();
  }, [fetchDatasets]);

  /* PDFs are read in the background: refresh until they are done */
  useEffect(() => {
    if (!datasets.some((d) => d.status === "processing")) return;
    const timer = setTimeout(fetchDatasets, 4000);
    return () => clearTimeout(timer);
  }, [datasets, fetchDatasets]);

  /* ---- Handlers passed to Layout → DatasetsPanel → FileUpload / DatasetList ---- */
  const handleUploadComplete = useCallback(() => {
    fetchDatasets();
  }, [fetchDatasets]);

  const handleDeleteDataset = useCallback(
    async (id) => {
      setDeletingId(id);
      try {
        const res = await fetch(`/api/datasets/${id}`, {
          method: "DELETE",
          credentials: "include",
        });
        if (res.ok) fetchDatasets();
      } catch (err) {
        console.error("Delete failed:", err);
      } finally {
        setDeletingId(null);
      }
    },
    [fetchDatasets],
  );

  const handlePreview = useCallback(async (id) => {
    try {
      const res = await fetch(`/api/datasets/${id}/preview`, {
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        setPreviewData(data);
      }
    } catch (err) {
      console.error("Preview failed:", err);
    }
  }, []);

  const handleNewChat = useCallback(() => {
    // Clear chat by remounting ChatInterface — the simplest approach
    // is to toggle a key on the component
    setPreviewData(null);
    setChatKey((k) => k + 1);
  }, []);

  const [chatKey, setChatKey] = useState(0);

  return (
    <Layout
      datasets={datasets}
      onUploadComplete={handleUploadComplete}
      onDeleteDataset={handleDeleteDataset}
      deletingId={deletingId}
      onPreview={handlePreview}
      onNewChat={handleNewChat}
    >
      {/* Preview overlay */}
      {previewData && (
        <div className="absolute inset-0 z-30 bg-black/30 flex items-center justify-center p-6 animate-fade-in">
          <div className="glass-card w-full max-w-4xl max-h-[80vh] overflow-auto p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold text-slate-800">
                Data Preview
              </h3>
              <button
                onClick={() => setPreviewData(null)}
                className="px-3 py-1 rounded-lg text-sm text-slate-500 hover:bg-slate-100 transition-colors cursor-pointer"
              >
                Close
              </button>
            </div>
            <DataTable
              data={previewData.rows}
              columns={previewData.columns}
            />
          </div>
        </div>
      )}

      {/* Chat */}
      <ChatInterface key={chatKey} datasets={datasets} onUploadComplete={handleUploadComplete} />
    </Layout>
  );
}
