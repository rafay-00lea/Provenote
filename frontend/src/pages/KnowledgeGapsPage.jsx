import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { HelpCircle, RefreshCw, CheckSquare, FilePlus2, X, Clock, ExternalLink } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { gapsApi } from '../api/gaps';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';
import { EmptyState } from '../components/EmptyState';

const KIND_ORDER = [
  { key: 'incomplete_decision', label: 'Incomplete Decisions', badge: 'danger' },
  { key: 'broken_link', label: 'Broken / Unresolved Links', badge: 'warning' },
  { key: 'undefined_concept', label: 'Undefined Concepts', badge: 'purple' },
  { key: 'open_question', label: 'Open Questions', badge: 'primary' },
  { key: 'sparse_topic', label: 'Sparse Topics', badge: 'default' },
];

const STATUS_VARIANT = {
  open: 'warning',
  accepted: 'success',
  dismissed: 'default',
  deferred: 'purple',
  closed: 'primary',
};

function GapItemRow({ gap, isEditor, busy, onReview }) {
  const [rationale, setRationale] = useState('');
  const [valError, setValError] = useState(null);

  const submit = (action, create = null) => {
    const trimmed = rationale.trim();
    if (!trimmed) {
      setValError('Rationale is required before reviewing a gap.');
      return;
    }
    setValError(null);
    const payload = { action, rationale: trimmed };
    if (create) payload.create = create;
    onReview(gap.id, payload);
  };

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
      <div className="flex items-start justify-between gap-2 flex-wrap">
        <div>
          <h3 className="text-sm font-bold text-slate-900">{gap.title}</h3>
          <p className="text-xs text-slate-600 mt-1">{gap.explanation}</p>
          <p className="text-xs text-slate-500 italic mt-0.5">{gap.suggested_action}</p>
        </div>
        <Badge variant={STATUS_VARIANT[gap.status] || 'default'} size="xs">
          {gap.status}
        </Badge>
      </div>

      {/* Evidence links */}
      {gap.evidence && gap.evidence.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Sources:</span>
          {gap.evidence.map((ev, idx) =>
            ev.readable ? (
              <Link
                key={`${ev.entity_id}-${idx}`}
                to={ev.entity_type === 'decision' ? `/decisions/${ev.entity_id}` : `/knowledge/${ev.entity_id}`}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-100 hover:underline"
              >
                {ev.title}
                <ExternalLink className="w-3 h-3" />
              </Link>
            ) : (
              <span key={`${ev.entity_id}-${idx}`} className="px-2 py-0.5 rounded bg-slate-100 text-slate-500">
                {ev.title}
              </span>
            )
          )}
        </div>
      )}

      {/* Linked outputs */}
      {(gap.created_task_id || gap.created_note_id) && (
        <div className="flex flex-wrap gap-3 text-xs">
          {gap.created_task_id && (
            <Link to={`/tasks/${gap.created_task_id}`} className="text-emerald-700 font-semibold hover:underline">
              View created task &rarr;
            </Link>
          )}
          {gap.created_note_id && (
            <Link to={`/knowledge/${gap.created_note_id}`} className="text-blue-700 font-semibold hover:underline">
              View created note &rarr;
            </Link>
          )}
        </div>
      )}

      {isEditor && gap.status === 'open' && (
        <div className="pt-2 border-t border-slate-100 space-y-2">
          <input
            type="text"
            aria-label={`Rationale for ${gap.title}`}
            value={rationale}
            onChange={(e) => setRationale(e.target.value)}
            placeholder="Required rationale (e.g., 'Create follow-up task to collect evidence')..."
            className="w-full px-3 py-1.5 rounded-lg border border-slate-300 text-xs"
          />
          {valError && <p className="text-xs text-rose-600 font-medium">{valError}</p>}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => submit('accept', 'task')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium disabled:opacity-50"
            >
              <CheckSquare className="w-3.5 h-3.5" /> Create task
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => submit('accept', 'note')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium disabled:opacity-50"
            >
              <FilePlus2 className="w-3.5 h-3.5" /> Create stub note
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => submit('defer')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-800 text-xs font-medium disabled:opacity-50"
            >
              <Clock className="w-3.5 h-3.5" /> Defer
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => submit('dismiss')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 text-xs font-medium disabled:opacity-50"
            >
              <X className="w-3.5 h-3.5" /> Dismiss
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function KnowledgeGapsPage() {
  const { activeWorkspace, isEditor } = useWorkspace();

  const [gaps, setGaps] = useState([]);
  const [kindFilter, setKindFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isScanning, setIsScanning] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    if (!activeWorkspace) return;
    let active = true;
    const params = {};
    if (kindFilter) params.kind = kindFilter;
    if (statusFilter) params.status = statusFilter;

    gapsApi
      .list(activeWorkspace.id, params)
      .then((data) => {
        if (active) {
          setGaps(Array.isArray(data) ? data : []);
          setError(null);
        }
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Failed to load knowledge gaps');
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [activeWorkspace, kindFilter, statusFilter, reloadTick]);

  const handleScan = async () => {
    if (!activeWorkspace) return;
    setIsScanning(true);
    setError(null);
    try {
      const res = await gapsApi.scan(activeWorkspace.id);
      setSuccessMsg(
        `Scan complete: ${res.new_gaps} new gap(s), ${res.auto_closed_questions} question(s) auto-closed, ${res.total_open} open.`
      );
      setReloadTick((t) => t + 1);
    } catch (err) {
      setError(err.response?.data?.detail || 'Gap scan failed');
    } finally {
      setIsScanning(false);
    }
  };

  const handleReview = async (gapId, payload) => {
    if (!activeWorkspace) return;
    setBusyId(gapId);
    setError(null);
    try {
      await gapsApi.review(activeWorkspace.id, gapId, payload);
      setSuccessMsg(`Gap updated (${payload.action}).`);
      setReloadTick((t) => t + 1);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to review gap');
    } finally {
      setBusyId(null);
    }
  };

  if (!activeWorkspace) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to inspect knowledge gaps."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <HelpCircle className="w-6 h-6 text-amber-600" />
            Knowledge Gaps
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Identify incomplete decisions, unresolved links, undefined concepts, open questions, and sparse topics.
          </p>
        </div>

        {isEditor && (
          <button
            type="button"
            disabled={isScanning}
            onClick={handleScan}
            className="inline-flex items-center gap-2 px-4 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-lg text-sm font-medium transition shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${isScanning ? 'animate-spin' : ''}`} />
            {isScanning ? 'Scanning...' : 'Scan Knowledge Gaps'}
          </button>
        )}
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center gap-3">
        <select
          aria-label="Filter by kind"
          value={kindFilter}
          onChange={(e) => setKindFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
        >
          <option value="">All Kinds</option>
          {KIND_ORDER.map((k) => (
            <option key={k.key} value={k.key}>{k.label}</option>
          ))}
        </select>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
        >
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="accepted">Accepted</option>
          <option value="deferred">Deferred</option>
          <option value="dismissed">Dismissed</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      {isLoading ? (
        <LoadingSpinner text="Loading knowledge gaps..." />
      ) : gaps.length === 0 ? (
        <EmptyState
          icon={HelpCircle}
          title="No knowledge gaps found"
          description="Run a workspace gap scan to check decisions, links, concepts, and open questions."
        />
      ) : (
        <div className="space-y-6">
          {KIND_ORDER.map((group) => {
            const items = gaps.filter((g) => g.kind === group.key);
            if (items.length === 0) return null;
            return (
              <section key={group.key} className="space-y-3">
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-bold text-slate-800">{group.label}</h2>
                  <Badge variant={group.badge} size="xs">{items.length}</Badge>
                </div>
                <div className="space-y-3">
                  {items.map((g) => (
                    <GapItemRow
                      key={g.id}
                      gap={g}
                      isEditor={isEditor}
                      busy={busyId === g.id}
                      onReview={handleReview}
                    />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
