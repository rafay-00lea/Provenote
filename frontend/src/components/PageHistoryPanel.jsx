import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Clock, History, GitCompare, RotateCcw } from 'lucide-react';
import { knowledgeApi } from '../api/knowledge';
import { notebooksApi } from '../api/notebooks';
import { Alert } from './Alert';

export function PageHistoryPanel({
  workspaceId,
  item,
  history = [],
  isEditor = false,
  onCompareWithCurrent,
  onVersionRestored,
}) {
  const rootId = item?.root_item_id || item?.id;
  const currentVersionNumber = item?.version_number || 1;

  // View as of... state
  const [asOfInput, setAsOfInput] = useState('');
  const [asOfResult, setAsOfResult] = useState(null);
  const [asOfMessage, setAsOfMessage] = useState(null);
  const [isAsOfLoading, setIsAsOfLoading] = useState(false);

  // Restore confirmation state
  const [confirmVersion, setConfirmVersion] = useState(null);
  const [isRestoring, setIsRestoring] = useState(false);
  const [restoreError, setRestoreError] = useState(null);

  const handleAsOfQuery = async () => {
    if (!asOfInput || !workspaceId || !item?.id) return;
    setIsAsOfLoading(true);
    setAsOfResult(null);
    setAsOfMessage(null);
    try {
      const res = await knowledgeApi.get(workspaceId, item.id, {
        as_of: new Date(asOfInput).toISOString(),
      });
      setAsOfResult(res);
    } catch (err) {
      if (err.response?.status === 404) {
        setAsOfMessage('No version recorded before this time');
      } else {
        setAsOfMessage(err.response?.data?.detail || 'Failed to retrieve historical snapshot');
      }
    } finally {
      setIsAsOfLoading(false);
    }
  };

  const handleConfirmRestore = async (versionNumber) => {
    if (!workspaceId || !rootId) return;
    setIsRestoring(true);
    setRestoreError(null);
    try {
      const restored = await notebooksApi.restorePageVersion(workspaceId, rootId, {
        version_number: versionNumber,
        base_version_number: currentVersionNumber,
      });
      setConfirmVersion(null);
      onVersionRestored?.(restored);
    } catch (err) {
      setRestoreError(
        err.response?.data?.detail?.message ||
          err.response?.data?.detail ||
          'Failed to restore version'
      );
    } finally {
      setIsRestoring(false);
    }
  };

  const orderedHistory = [...history].sort(
    (a, b) => (b.version_number || 0) - (a.version_number || 0)
  );

  return (
    <div className="space-y-6" data-testid="page-history-panel">
      {/* View as of... Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <Clock className="w-4 h-4 text-blue-600" />
          View as of…
        </h2>
        <p className="text-xs text-slate-500">
          Time basis: version recorded creation time (UTC).
        </p>
        <div className="space-y-2">
          <input
            type="datetime-local"
            aria-label="View as of timestamp"
            value={asOfInput}
            onChange={(e) => setAsOfInput(e.target.value)}
            className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-xs focus:ring-2 focus:ring-blue-500/20"
          />
          <button
            type="button"
            onClick={handleAsOfQuery}
            disabled={!asOfInput || isAsOfLoading}
            className="w-full py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-xs font-medium transition disabled:opacity-50"
          >
            {isAsOfLoading ? 'Retrieving…' : 'View as of'}
          </button>
        </div>

        {asOfMessage && (
          <div
            role="status"
            className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-600"
          >
            {asOfMessage}
          </div>
        )}

        {asOfResult && (
          <div className="mt-2 p-3 rounded-lg bg-blue-50/50 border border-blue-200 text-xs space-y-1">
            <div className="font-semibold text-blue-900">
              Snapshot (v{asOfResult.version_number})
            </div>
            <div>Title: {asOfResult.title}</div>
            <div>Recorded: {new Date(asOfResult.created_at).toLocaleString()}</div>
            <div className="text-slate-600 line-clamp-3 mt-1 italic">
              &ldquo;{asOfResult.content}&rdquo;
            </div>
            <Link
              to={`/knowledge/${asOfResult.id}`}
              className="inline-block text-blue-600 hover:underline font-medium mt-1"
            >
              Open v{asOfResult.version_number}
            </Link>
          </div>
        )}
      </div>

      {/* Version History List */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <History className="w-4 h-4 text-purple-600" />
          Version History ({orderedHistory.length})
        </h2>

        {restoreError && (
          <Alert type="error" message={restoreError} onClose={() => setRestoreError(null)} />
        )}

        <div className="space-y-3">
          {orderedHistory.map((v) => {
            const isCurrent = v.id === item?.id;
            const isConfirming = confirmVersion === v.version_number;
            return (
              <div
                key={v.id}
                data-testid={`history-version-${v.version_number}`}
                className={`p-3 rounded-lg border transition space-y-1.5 ${
                  isCurrent
                    ? 'border-blue-400 bg-blue-50/30'
                    : 'border-slate-200 bg-slate-50/50 hover:bg-slate-100/70'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-xs text-slate-800">
                    Version {v.version_number}
                  </span>
                  {isCurrent ? (
                    <span className="text-xs text-blue-600 font-medium">Current</span>
                  ) : (
                    <Link
                      to={`/knowledge/${v.id}`}
                      className="text-xs text-blue-600 hover:underline font-medium"
                    >
                      View
                    </Link>
                  )}
                </div>

                <div className="text-xs text-slate-600">
                  {v.change_summary ||
                    (v.version_number === 1 ? 'Initial version' : `Update v${v.version_number}`)}
                </div>
                <div className="text-[11px] text-slate-500">
                  {v.changed_by_name || 'Workspace editor'} ·{' '}
                  {new Date(v.created_at).toLocaleString()}
                </div>

                {!isCurrent && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => onCompareWithCurrent?.(v.id, item.id)}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-[11px] font-medium"
                    >
                      <GitCompare className="w-3 h-3" /> Compare with current
                    </button>
                    {isEditor && !isConfirming && (
                      <button
                        type="button"
                        onClick={() => setConfirmVersion(v.version_number)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800 text-[11px] font-medium"
                      >
                        <RotateCcw className="w-3 h-3" /> Restore this version
                      </button>
                    )}
                  </div>
                )}

                {isEditor && isConfirming && (
                  <div className="p-2 rounded bg-amber-50 border border-amber-200 text-xs space-y-2">
                    <div className="text-amber-900 font-medium">
                      Create a new version from v{v.version_number}?
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={isRestoring}
                        onClick={() => handleConfirmRestore(v.version_number)}
                        className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white text-[11px] font-medium disabled:opacity-50"
                      >
                        {isRestoring ? 'Restoring…' : 'Confirm restore'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmVersion(null)}
                        className="px-2 py-1 rounded border border-slate-200 bg-white text-slate-600 text-[11px]"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
