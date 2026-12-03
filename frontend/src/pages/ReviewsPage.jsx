import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Clock,
  CheckCircle2,
  XCircle,
  Calendar,
  RefreshCw,
  HelpCircle,
  FileText,
  History,
} from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { reviewsApi } from '../api/reviews';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { EmptyState } from '../components/EmptyState';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';

export function ReviewsPage() {
  const { activeWorkspace, isEditor } = useWorkspace();

  const [flags, setFlags] = useState([]);
  const [statusFilter, setStatusFilter] = useState('open');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Defer Modal State
  const [deferFlagId, setDeferFlagId] = useState(null);
  const [deferUntil, setDeferUntil] = useState('');
  const [deferNotes, setDeferNotes] = useState('');
  const [isDeferring, setIsDeferring] = useState(false);

  // Scan stale trigger
  const [isScanning, setIsScanning] = useState(false);

  // Audit history for flag
  const [historyFlag, setHistoryFlag] = useState(null);
  const [historyLogs, setHistoryLogs] = useState([]);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);

  const fetchFlags = useCallback(async () => {
    if (!activeWorkspace) return;
    setIsLoading(true);
    setError(null);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      const data = await reviewsApi.list(activeWorkspace.id, params);
      setFlags(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Failed to load review flags:', err);
      setError(err.response?.data?.detail || 'Failed to load review flags');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, statusFilter]);

  useEffect(() => {
    fetchFlags();
  }, [fetchFlags]);

  const handleScanStale = async () => {
    setIsScanning(true);
    try {
      const res = await reviewsApi.scanStale(activeWorkspace.id);
      setSuccessMsg(`Staleness scan complete: ${res.length || 0} flagged records found.`);
      fetchFlags();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to scan stale records');
    } finally {
      setIsScanning(false);
    }
  };

  const handleDismiss = async (flagId) => {
    try {
      await reviewsApi.dismiss(activeWorkspace.id, flagId);
      setSuccessMsg('Review flag dismissed.');
      fetchFlags();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to dismiss flag');
    }
  };

  const handleConfirm = async (flagId) => {
    try {
      await reviewsApi.confirm(activeWorkspace.id, flagId);
      setSuccessMsg('Review flag confirmed.');
      fetchFlags();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to confirm flag');
    }
  };

  const handleResolve = async (flagId) => {
    try {
      await reviewsApi.resolve(activeWorkspace.id, flagId);
      setSuccessMsg('Review flag marked as resolved.');
      fetchFlags();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to resolve flag');
    }
  };

  const handleDeferSubmit = async (e) => {
    e.preventDefault();
    if (!deferUntil) return;
    setIsDeferring(true);
    try {
      await reviewsApi.defer(
        activeWorkspace.id,
        deferFlagId,
        new Date(deferUntil).toISOString(),
        deferNotes
      );
      setSuccessMsg('Flag deferred until specified date.');
      setDeferFlagId(null);
      setDeferUntil('');
      setDeferNotes('');
      fetchFlags();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to defer flag');
    } finally {
      setIsDeferring(false);
    }
  };

  const viewHistory = async (flag) => {
    setHistoryFlag(flag);
    setIsHistoryLoading(true);
    try {
      const logs = await reviewsApi.getHistory(activeWorkspace.id, flag.id);
      setHistoryLogs(Array.isArray(logs) ? logs : []);
    } catch (err) {
      console.error('Failed to get flag history:', err);
      setHistoryLogs([]);
    } finally {
      setIsHistoryLoading(false);
    }
  };

  if (!activeWorkspace) {
    return (
      <div className="p-8">
        <Alert type="warning" message="Select a workspace to view reviews and conflict flags." />
      </div>
    );
  }

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Staleness & Conflict Review</h1>
          <p className="text-slate-500 text-sm mt-0.5">
            Identify stale records past review dates and review suggested conflict candidates in {activeWorkspace.name}
          </p>
        </div>
        {isEditor && (
          <button
            type="button"
            onClick={handleScanStale}
            disabled={isScanning}
            className="inline-flex items-center gap-2 px-4 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-lg text-sm font-medium transition shadow-sm self-start sm:self-auto disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${isScanning ? 'animate-spin' : ''}`} />
            Scan For Stale Records
          </button>
        )}
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Filter tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200">
        {['open', 'confirmed', 'deferred', 'dismissed', 'resolved', ''].map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => setStatusFilter(s)}
            className={`px-4 py-2.5 text-sm font-medium transition border-b-2 capitalize ${
              statusFilter === s
                ? 'border-amber-600 text-amber-700 font-semibold'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            {s || 'All Statuses'}
          </button>
        ))}
      </div>

      {/* Flags List */}
      {isLoading ? (
        <LoadingSpinner text="Fetching review flags..." />
      ) : flags.length === 0 ? (
        <EmptyState
          icon={CheckCircle2}
          title="No review flags found"
          description={
            statusFilter
              ? `No ${statusFilter} review flags at this time.`
              : 'All knowledge and decisions are currently fresh and up to date.'
          }
        />
      ) : (
        <div className="space-y-4">
          {flags.map((flag) => {
            const isStale = flag.flag_type === 'stale';
            const isConflict = flag.flag_type === 'conflict';
            return (
              <div
                key={flag.id}
                className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge variant={isStale ? 'stale' : 'suggestion'}>
                      {isStale ? 'Stale Record' : 'Conflict Suggestion'}
                    </Badge>
                    <Badge variant="default" size="xs">
                      Status: {flag.status}
                    </Badge>
                    {isConflict && (
                      <span className="text-xs px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 font-semibold">
                        AI Candidate (Suggestion Only)
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-slate-400">
                    Flagged: {new Date(flag.created_at).toLocaleString()}
                  </span>
                </div>

                {/* Flag Reason */}
                <div>
                  <h3 className="text-base font-semibold text-slate-900">{flag.reason}</h3>
                  {flag.knowledge_item && (
                    <Link
                      to={`/knowledge/${flag.knowledge_item.id}`}
                      className="text-xs font-medium text-blue-600 hover:underline inline-flex items-center gap-1 mt-1"
                    >
                      <FileText className="w-3.5 h-3.5" /> Target:{' '}
                      {flag.knowledge_item.title} (v{flag.knowledge_item.version_number || 1})
                    </Link>
                  )}
                  {flag.conflicting_item && (
                    <div className="text-xs font-medium text-purple-700 inline-flex items-center gap-1 mt-1 ml-4">
                      Conflicting candidate: {flag.conflicting_item.title} (v{flag.conflicting_item.version_number || 1})
                    </div>
                  )}
                </div>

                {/* Action Controls for authorized editors */}
                <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
                  <button
                    type="button"
                    onClick={() => viewHistory(flag)}
                    className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800 transition"
                  >
                    <History className="w-3.5 h-3.5" /> Review Actions Log
                  </button>

                  {isEditor && flag.status === 'open' && (
                    <div className="flex items-center gap-2 flex-wrap">
                      <button
                        type="button"
                        onClick={() => handleConfirm(flag.id)}
                        className="px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg text-xs font-medium transition"
                      >
                        Confirm
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setDeferFlagId(flag.id);
                          setDeferUntil('');
                          setDeferNotes('');
                        }}
                        className="px-3 py-1.5 bg-amber-50 hover:bg-amber-100 text-amber-700 border border-amber-200 rounded-lg text-xs font-medium transition"
                      >
                        Defer...
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDismiss(flag.id)}
                        className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-medium transition"
                      >
                        Dismiss
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResolve(flag.id)}
                        className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-medium transition"
                      >
                        Resolve
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Defer Modal */}
      <Modal isOpen={!!deferFlagId} onClose={() => setDeferFlagId(null)} title="Defer Review Flag">
        <form onSubmit={handleDeferSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Defer Review Until <span className="text-rose-500">*</span>
            </label>
            <input
              type="date"
              required
              value={deferUntil}
              onChange={(e) => setDeferUntil(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-amber-500/20"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Notes / Reason for Deferral</label>
            <textarea
              rows={3}
              value={deferNotes}
              onChange={(e) => setDeferNotes(e.target.value)}
              placeholder="e.g. Awaiting final Q3 architectural roadmap before revising..."
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-amber-500/20"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setDeferFlagId(null)}
              className="px-4 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isDeferring}
              className="px-4 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50"
            >
              {isDeferring ? 'Saving...' : 'Defer Flag'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Action History Log Modal */}
      <Modal isOpen={!!historyFlag} onClose={() => setHistoryFlag(null)} title="Review Action Audit Trail">
        <div className="space-y-3">
          <p className="text-xs text-slate-500">
            Audit history of actions taken by authorized reviewers on this flag:
          </p>
          {isHistoryLoading ? (
            <LoadingSpinner size="sm" text="Loading action log..." />
          ) : historyLogs.length === 0 ? (
            <p className="text-xs text-slate-400 py-4 text-center">No review actions recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {historyLogs.map((log) => (
                <div key={log.id} className="p-3 rounded-lg border border-slate-100 bg-slate-50 text-xs space-y-1">
                  <div className="flex items-center justify-between font-semibold text-slate-800">
                    <span className="capitalize font-mono text-blue-700">Action: {log.action}</span>
                    <span className="text-slate-400 font-normal">
                      {new Date(log.created_at).toLocaleString()}
                    </span>
                  </div>
                  {log.notes && <p className="text-slate-600 italic">"{log.notes}"</p>}
                  {log.defer_until && (
                    <div className="text-amber-700">
                      Deferred until: {new Date(log.defer_until).toLocaleDateString()}
                    </div>
                  )}
                  <div className="text-slate-400 text-[10px]">
                    Reviewer: {log.user?.full_name || log.user?.email || 'User'}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}
