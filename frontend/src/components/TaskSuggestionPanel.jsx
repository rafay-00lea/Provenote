import { Check, X, Sparkles } from 'lucide-react';
import { Badge } from './Badge';

export function TaskSuggestionPanel({
  suggestions = [],
  isEditor = false,
  busyId = null,
  onAccept,
  onReject,
  title = 'Suggested Tasks',
  emptyText = 'No pending task suggestions.',
}) {
  return (
    <div className="bg-white rounded-xl border border-indigo-200 p-5 shadow-sm space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-indigo-600" />
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          <Badge variant="suggestion" size="xs">
            Suggestion — requires confirmation
          </Badge>
        </div>
        <span className="text-xs text-slate-500">{suggestions.length} pending</span>
      </div>

      {suggestions.length === 0 ? (
        <p className="text-xs text-slate-500 py-1">{emptyText}</p>
      ) : (
        <ul className="space-y-2">
          {suggestions.map((s) => (
            <li
              key={s.id}
              className="flex items-center justify-between gap-3 p-3 rounded-lg border border-slate-200 bg-slate-50/70"
            >
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-800">{s.text}</p>
                <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-500">
                  <Badge variant="suggestion" size="xs">
                    {s.suggestion_label || 'suggestion'} ({s.method})
                  </Badge>
                  <span>v{s.source_version}</span>
                </div>
              </div>
              {isEditor && (
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={busyId === s.id}
                    onClick={() => onAccept(s.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-medium transition"
                  >
                    <Check className="w-3.5 h-3.5" /> Accept
                  </button>
                  <button
                    type="button"
                    disabled={busyId === s.id}
                    onClick={() => onReject(s.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-100 disabled:opacity-50 text-slate-700 text-xs font-medium transition"
                  >
                    <X className="w-3.5 h-3.5" /> Reject
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
