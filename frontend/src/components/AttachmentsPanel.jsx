import { useState, useEffect, useCallback } from 'react';
import { Paperclip, Upload, Download, Trash2 } from 'lucide-react';
import { notebooksApi } from '../api/notebooks';
import { Alert } from './Alert';

function formatBytes(bytes) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function AttachmentsPanel({ workspaceId, rootId, isEditor = false }) {
  const [attachments, setAttachments] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState(null);

  const loadAttachments = useCallback(async () => {
    if (!workspaceId || !rootId) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await notebooksApi.listAttachments(workspaceId, rootId);
      setAttachments(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load attachments');
    } finally {
      setIsLoading(false);
    }
  }, [workspaceId, rootId]);

  useEffect(() => {
    let active = true;
    async function init() {
      if (!workspaceId || !rootId) return;
      try {
        const data = await notebooksApi.listAttachments(workspaceId, rootId);
        if (active) {
          setAttachments(Array.isArray(data) ? data : []);
          setError(null);
        }
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Failed to load attachments');
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [workspaceId, rootId]);

  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !workspaceId || !rootId) return;
    setIsUploading(true);
    setError(null);
    try {
      await notebooksApi.uploadAttachment(workspaceId, rootId, file);
      await loadAttachments();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to upload attachment');
    } finally {
      setIsUploading(false);
    }
  };

  const handleDownload = async (att) => {
    try {
      const blob = await notebooksApi.downloadAttachment(workspaceId, rootId, att.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = att.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to download attachment');
    }
  };

  const handleDelete = async (attId) => {
    setError(null);
    try {
      await notebooksApi.deleteAttachment(workspaceId, rootId, attId);
      await loadAttachments();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to delete attachment');
    }
  };

  return (
    <div
      className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3"
      data-testid="attachments-panel"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
          <Paperclip className="w-4 h-4 text-slate-500" />
          Attachments ({attachments.length})
        </h2>
        {isEditor && (
          <label className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-medium cursor-pointer transition">
            <Upload className="w-3.5 h-3.5" />
            {isUploading ? 'Uploading…' : 'Upload File'}
            <input
              type="file"
              aria-label="Upload attachment"
              accept=".png,.jpg,.jpeg,.pdf,.txt,.docx"
              onChange={handleUpload}
              disabled={isUploading}
              className="hidden"
            />
          </label>
        )}
      </div>

      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {isLoading ? (
        <p className="text-xs text-slate-400">Loading attachments…</p>
      ) : attachments.length === 0 ? (
        <p className="text-xs text-slate-400">No attachments yet. Allowed: PNG, JPG, PDF, TXT, DOCX (max 5 MB).</p>
      ) : (
        <ul className="space-y-2">
          {attachments.map((att) => (
            <li
              key={att.id}
              className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-xs"
            >
              <div className="min-w-0">
                <div className="font-medium text-slate-800 truncate">{att.filename}</div>
                <div className="text-slate-400">
                  {formatBytes(att.size)} · {att.mime}
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  onClick={() => handleDownload(att)}
                  aria-label={`Download ${att.filename}`}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-200 bg-white hover:bg-slate-100 text-slate-700"
                >
                  <Download className="w-3.5 h-3.5" /> Download
                </button>
                {isEditor && (
                  <button
                    type="button"
                    onClick={() => handleDelete(att.id)}
                    aria-label={`Delete ${att.filename}`}
                    className="p-1.5 rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
