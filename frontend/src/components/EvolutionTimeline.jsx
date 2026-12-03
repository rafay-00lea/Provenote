import { Link } from 'react-router-dom';
import {
  FilePlus2,
  GitBranch,
  ArrowRightCircle,
  RefreshCw,
  Edit3,
  Link as LinkIcon,
  Flag,
  CheckSquare,
  AlertTriangle,
  Lightbulb,
  GitFork,
  GitCompare,
  Lock,
  Clock,
} from 'lucide-react';
import { Badge } from './Badge';

function getEventIconConfig(type = '') {
  if (type === 'version_created') {
    return { Icon: FilePlus2, circleClass: 'bg-blue-100 text-blue-700 border-blue-200' };
  }
  if (type === 'decision_created') {
    return { Icon: GitBranch, circleClass: 'bg-purple-100 text-purple-700 border-purple-200' };
  }
  if (type === 'superseded') {
    return { Icon: ArrowRightCircle, circleClass: 'bg-amber-100 text-amber-700 border-amber-200' };
  }
  if (type === 'decision_status_changed') {
    return { Icon: RefreshCw, circleClass: 'bg-indigo-100 text-indigo-700 border-indigo-200' };
  }
  if (type === 'decision_updated') {
    return { Icon: Edit3, circleClass: 'bg-violet-100 text-violet-700 border-violet-200' };
  }
  if (type === 'evidence_added') {
    return { Icon: LinkIcon, circleClass: 'bg-teal-100 text-teal-700 border-teal-200' };
  }
  if (type.startsWith('review_flag_')) {
    return { Icon: Flag, circleClass: 'bg-orange-100 text-orange-700 border-orange-200' };
  }
  if (type === 'task_created_from_source') {
    return { Icon: CheckSquare, circleClass: 'bg-emerald-100 text-emerald-700 border-emerald-200' };
  }
  if (type === 'contradiction_confirmed' || type === 'contradiction_resolved') {
    return {
      Icon: AlertTriangle,
      circleClass:
        type === 'contradiction_confirmed'
          ? 'bg-rose-100 text-rose-700 border-rose-200'
          : 'bg-emerald-100 text-emerald-700 border-emerald-200',
    };
  }
  if (type === 'gap_accepted') {
    return { Icon: Lightbulb, circleClass: 'bg-sky-100 text-sky-700 border-sky-200' };
  }
  if (type === 'derived_note_linked' || type === 'linked_note') {
    return { Icon: GitFork, circleClass: 'bg-slate-100 text-slate-700 border-slate-300' };
  }
  return { Icon: Clock, circleClass: 'bg-slate-100 text-slate-600 border-slate-200' };
}

function getSourceHref(sourceRef) {
  if (!sourceRef || sourceRef.restricted || !sourceRef.entity_id) return null;
  if (sourceRef.entity_type === 'note') return `/knowledge/${sourceRef.entity_id}`;
  if (sourceRef.entity_type === 'decision') return `/decisions/${sourceRef.entity_id}`;
  if (sourceRef.entity_type === 'task') return `/tasks/${sourceRef.entity_id}`;
  if (sourceRef.entity_type === 'contradiction') return `/contradictions`;
  if (sourceRef.entity_type === 'gap') return `/gaps`;
  return null;
}

export function EvolutionTimeline({
  events = [],
  hasHistoryBeyondInitial = false,
  onCompareVersions = null,
}) {
  if (!events || events.length === 0) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        No evolution events recorded yet.
      </div>
    );
  }

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-5" data-testid="evolution-timeline">
      {!hasHistoryBeyondInitial && events.length <= 1 && (
        <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-600">
          No history beyond initial creation yet. Subsequent edits, links, reviews, or conversions will appear here in chronological order.
        </div>
      )}

      <ol className="relative border-l-2 border-slate-200 ml-3 pl-6 space-y-5" aria-label="Evolution timeline">
        {events.map((ev, idx) => {
          const { Icon, circleClass } = getEventIconConfig(ev.type);
          const href = getSourceHref(ev.source_ref);
          const hasOutcomeChange = Boolean(ev.highlights?.outcome_changed);
          const hasRationaleChange = Boolean(ev.highlights?.rationale_changed);
          const hasAnyHighlight = hasOutcomeChange || hasRationaleChange;
          const canCompare =
            ev.type === 'version_created' &&
            Boolean(ev.source_ref?.previous_version_id) &&
            Boolean(ev.source_ref?.entity_id) &&
            typeof onCompareVersions === 'function';

          return (
            <li
              key={`${ev.type}-${ev.at}-${idx}`}
              data-testid="evolution-event-item"
              data-event-type={ev.type}
              className={`relative rounded-xl border p-4 transition ${
                hasAnyHighlight
                  ? 'border-amber-300 bg-amber-50/40'
                  : 'border-slate-200 bg-slate-50/40'
              }`}
            >
              <span
                className={`absolute -left-[37px] top-4 flex items-center justify-center w-7 h-7 rounded-full border shadow-xs ${circleClass}`}
                title={ev.type}
              >
                <Icon className="w-3.5 h-3.5" aria-hidden="true" />
              </span>

              <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">{ev.title}</span>
                  <Badge variant="default" size="xs">
                    {ev.type}
                  </Badge>
                  {hasOutcomeChange && (
                    <Badge variant="warning" size="xs">
                      Outcome changed
                    </Badge>
                  )}
                  {hasRationaleChange && (
                    <Badge variant="purple" size="xs">
                      Rationale changed
                    </Badge>
                  )}
                </div>
                <time className="text-xs text-slate-500" dateTime={ev.at}>
                  {new Date(ev.at).toLocaleString()}
                </time>
              </div>

              {ev.detail && (
                <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-wrap">{ev.detail}</p>
              )}

              {hasAnyHighlight && (
                <div className="mt-3 space-y-2 rounded-lg border border-amber-200 bg-white p-3 text-xs">
                  {hasOutcomeChange && (
                    <div className="space-y-1">
                      <div className="font-semibold text-amber-900">Highlighted Outcome Change</div>
                      {ev.highlights.previous_outcome && (
                        <div className="text-rose-700 bg-rose-50 px-2 py-1 rounded border border-rose-100 line-through">
                          Previous: {ev.highlights.previous_outcome}
                        </div>
                      )}
                      {ev.highlights.new_outcome && (
                        <div className="text-emerald-800 bg-emerald-50 px-2 py-1 rounded border border-emerald-100 font-medium">
                          Updated: {ev.highlights.new_outcome}
                        </div>
                      )}
                    </div>
                  )}
                  {hasRationaleChange && (
                    <div className="space-y-1">
                      <div className="font-semibold text-purple-900">Highlighted Rationale Change</div>
                      {ev.highlights.previous_rationale && (
                        <div className="text-rose-700 bg-rose-50 px-2 py-1 rounded border border-rose-100 line-through">
                          Previous: {ev.highlights.previous_rationale}
                        </div>
                      )}
                      {ev.highlights.new_rationale && (
                        <div className="text-emerald-800 bg-emerald-50 px-2 py-1 rounded border border-emerald-100 font-medium">
                          Updated: {ev.highlights.new_rationale}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                <div className="flex flex-wrap items-center gap-3">
                  <span>
                    Actor: <strong className="text-slate-700">{ev.actor_name || ev.actor_id || 'System'}</strong>
                  </span>
                  {ev.source_ref?.restricted ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                      <Lock className="w-3 h-3" /> {ev.source_ref.label || 'Restricted linked record'}
                    </span>
                  ) : href ? (
                    <Link to={href} className="text-blue-600 hover:underline font-medium">
                      View {ev.source_ref.label || ev.source_ref.entity_type}
                    </Link>
                  ) : null}
                </div>

                {canCompare && (
                  <button
                    type="button"
                    onClick={() =>
                      onCompareVersions(ev.source_ref.previous_version_id, ev.source_ref.entity_id)
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-medium transition"
                  >
                    <GitCompare className="w-3.5 h-3.5" /> Compare with previous
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
