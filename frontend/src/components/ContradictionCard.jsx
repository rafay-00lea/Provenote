import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Check, X, Clock, CheckCircle2, ExternalLink, AlertTriangle } from 'lucide-react';
import { Badge } from './Badge';

const CONFIDENCE_VARIANT = {
  high: 'danger',
  medium: 'warning',
  low: 'default',
};

const STATUS_VARIANT = {
  suggested: 'suggestion',
  confirmed: 'danger',
  dismissed: 'default',
  deferred: 'warning',
  resolved: 'success',
};

function SourceHeader({ type, id, version, title, readable }) {
  if (!readable) {
    return (
      <span className="text-xs font-semibold text-slate-500">
        {title || '[Restricted source]'}
      </span>
    );
  }
  const to = type === 'decision' ? `/decisions/${id}` : `/knowledge/${id}`;
  return (
    <Link
      to={to}
      className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:underline"
    >
      <span>{title || `${type} record`}</span>
      <span className="text-slate-400 font-normal">(v{version})</span>
      <ExternalLink className="w-3 h-3" />
    </Link>
  );
}

export function ContradictionCard({
  candidate,
  isEditor = false,
  busy = false,
  onReview,
}) {
  const [rationale, setRationale] = useState('');
  const [validationError, setValidationError] = useState(null);
  const [supersedeSourceId, setSupersedeSourceId] = useState('');

  const submitAction = (action) => {
    const trimmed = rationale.trim();
    if (!trimmed) {
      setValidationError('Rationale is required before recording a contradiction decision.');
      return;
    }
    setValidationError(null);
    const payload = { action, rationale: trimmed };
    if (action === 'resolve' && supersedeSourceId) {
      payload.supersede_source_id = supersedeSourceId;
    }
    onReview(candidate.id, payload);
  };

  const canSupersedeNotes =
    candidate.source_a_type === 'note' &&
    candidate.source_b_type === 'note' &&
    candidate.source_a_readable &&
    candidate.source_b_readable;

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 flex-wrap">
          <Badge variant="suggestion" size="xs">
            Suggestion — not a fact
          </Badge>
          <Badge variant={CONFIDENCE_VARIANT[candidate.confidence] || 'default'} size="xs">
            {candidate.confidence} confidence
          </Badge>
          <Badge variant="purple" size="xs">
            {candidate.type}
          </Badge>
          <Badge variant="default" size="xs">
            {candidate.method}
          </Badge>
        </div>
        <Badge variant={STATUS_VARIANT[candidate.status] || 'default'} size="sm">
          {candidate.status}
        </Badge>
      </div>

      {/* Side-by-side statements */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider font-bold text-slate-500">
              Source A ({candidate.source_a_type})
            </span>
            <SourceHeader
              type={candidate.source_a_type}
              id={candidate.source_a_id}
              version={candidate.source_a_version}
              title={candidate.source_a_title}
              readable={candidate.source_a_readable}
            />
          </div>
          <p className="text-sm text-slate-800 whitespace-pre-wrap">{candidate.statement_a}</p>
        </div>

        <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider font-bold text-slate-500">
              Source B ({candidate.source_b_type})
            </span>
            <SourceHeader
              type={candidate.source_b_type}
              id={candidate.source_b_id}
              version={candidate.source_b_version}
              title={candidate.source_b_title}
              readable={candidate.source_b_readable}
            />
          </div>
          <p className="text-sm text-slate-800 whitespace-pre-wrap">{candidate.statement_b}</p>
        </div>
      </div>

      {/* Explanation */}
      <div className="flex items-start gap-2 text-xs text-slate-700 bg-amber-50/70 border border-amber-200/80 rounded-lg p-3">
        <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
        <span>{candidate.explanation}</span>
      </div>

      {isEditor && (
        <div className="pt-3 border-t border-slate-100 space-y-2.5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <input
              type="text"
              aria-label="Review rationale"
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder="Required rationale (why confirming, dismissing, deferring, or resolving)..."
              className="sm:col-span-2 px-3 py-1.5 rounded-lg border border-slate-300 text-xs"
            />
            {canSupersedeNotes && (
              <select
                aria-label="Optional note to mark superseded on resolve"
                value={supersedeSourceId}
                onChange={(e) => setSupersedeSourceId(e.target.value)}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
              >
                <option value="">Resolve without superseding</option>
                <option value={candidate.source_a_id}>
                  Supersede Source A ({candidate.source_a_title || 'Note A'})
                </option>
                <option value={candidate.source_b_id}>
                  Supersede Source B ({candidate.source_b_title || 'Note B'})
                </option>
              </select>
            )}
          </div>

          {validationError && (
            <p className="text-xs text-rose-600 font-medium">{validationError}</p>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => submitAction('confirm')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium disabled:opacity-50"
            >
              <Check className="w-3.5 h-3.5" /> Confirm Contradiction
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => submitAction('dismiss')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 text-xs font-medium disabled:opacity-50"
            >
              <X className="w-3.5 h-3.5" /> Dismiss
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => submitAction('defer')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-800 text-xs font-medium disabled:opacity-50"
            >
              <Clock className="w-3.5 h-3.5" /> Defer
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => submitAction('resolve')}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium disabled:opacity-50"
            >
              <CheckCircle2 className="w-3.5 h-3.5" /> Resolve
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
