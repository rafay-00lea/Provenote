import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  BookOpen,
  GitBranch,
  Bot,
  AlertTriangle,
  ArrowRight,
  PlusCircle,
  CheckSquare,
  GitCompareArrows,
  HelpCircle,
  Activity,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { dashboardApi } from '../api/dashboard';
import { RoleBadge } from '../components/Badge';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';

export function DashboardPage() {
  const { user } = useAuth();
  const { activeWorkspace, currentRole, isEditor } = useWorkspace();
  const [counts, setCounts] = useState({
    notes: 0,
    decisions: 0,
    open_tasks: 0,
    pending_reviews: 0,
    open_contradictions: 0,
    open_gaps: 0,
  });
  const [recentNotes, setRecentNotes] = useState([]);
  const [activityFeed, setActivityFeed] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    async function fetchDashboardData() {
      if (!activeWorkspace) return;
      try {
        const data = await dashboardApi.get(activeWorkspace.id);
        if (!active) return;
        setCounts(
          data?.counts || {
            notes: 0,
            decisions: 0,
            open_tasks: 0,
            pending_reviews: 0,
            open_contradictions: 0,
            open_gaps: 0,
          }
        );
        setRecentNotes(Array.isArray(data?.recent_notes) ? data.recent_notes : []);
        setActivityFeed(Array.isArray(data?.activity_feed) ? data.activity_feed : []);
        setError(null);
      } catch (err) {
        if (active) {
          console.error('Error fetching dashboard data:', err);
          setError('Failed to load dashboard metrics');
        }
      } finally {
        if (active) setIsLoading(false);
      }
    }
    fetchDashboardData();
    return () => {
      active = false;
    };
  }, [activeWorkspace]);

  if (!activeWorkspace) {
    return (
      <div className="p-8">
        <Alert type="warning" message="No active workspace selected. Please select or create a workspace." />
      </div>
    );
  }

  const isEmptyWorkspace =
    counts.notes === 0 && counts.decisions === 0 && counts.open_tasks === 0;

  const cards = [
    {
      label: 'Recent Notes',
      value: counts.notes,
      to: '/knowledge',
      icon: BookOpen,
      iconStyle: 'bg-blue-50 text-blue-600',
    },
    {
      label: 'Decision Records',
      value: counts.decisions,
      to: '/decisions',
      icon: GitBranch,
      iconStyle: 'bg-purple-50 text-purple-600',
    },
    {
      label: 'Open Tasks',
      value: counts.open_tasks,
      to: '/tasks',
      icon: CheckSquare,
      iconStyle: 'bg-emerald-50 text-emerald-600',
    },
    {
      label: 'Pending Reviews',
      value: counts.pending_reviews,
      to: '/reviews',
      icon: AlertTriangle,
      iconStyle: 'bg-amber-50 text-amber-600',
    },
    {
      label: 'Open Contradictions',
      value: counts.open_contradictions,
      to: '/contradictions',
      icon: GitCompareArrows,
      iconStyle: 'bg-rose-50 text-rose-600',
    },
    {
      label: 'Open Gaps',
      value: counts.open_gaps,
      to: '/gaps',
      icon: HelpCircle,
      iconStyle: 'bg-sky-50 text-sky-600',
    },
  ];

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-8">
      {/* Welcome header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Welcome back, {user?.full_name || user?.email || 'User'}
          </h1>
          <p className="text-slate-500 mt-1">
            Current Workspace: <span className="font-semibold text-slate-800">{activeWorkspace.name}</span>
            <span className="ml-3">
              <RoleBadge role={currentRole} />
            </span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {isEditor && (
            <>
              <Link
                to="/knowledge"
                className="inline-flex items-center gap-2 px-3.5 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition shadow-sm"
              >
                <PlusCircle className="w-4 h-4" />
                Add Knowledge
              </Link>
              <Link
                to="/decisions"
                className="inline-flex items-center gap-2 px-3.5 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-sm font-medium transition shadow-sm"
              >
                <GitBranch className="w-4 h-4" />
                New Decision
              </Link>
            </>
          )}
          <Link
            to="/ai"
            className="inline-flex items-center gap-2 px-3.5 py-2 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 rounded-lg text-sm font-medium transition"
          >
            <Bot className="w-4 h-4" />
            Query AI
          </Link>
        </div>
      </div>

      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4" data-testid="dashboard-cards">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.label}
              to={card.to}
              className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm hover:border-blue-300 transition flex items-center gap-4"
            >
              <div className={`w-11 h-11 rounded-lg flex items-center justify-center shrink-0 ${card.iconStyle}`}>
                <Icon className="w-5 h-5" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="text-xs font-medium text-slate-500">{card.label}</div>
                <div className="text-2xl font-bold text-slate-900">{card.value}</div>
              </div>
              <ArrowRight className="w-4 h-4 text-slate-300" />
            </Link>
          );
        })}
      </div>

      {!isLoading && isEmptyWorkspace && (
        <div className="p-4 rounded-xl bg-blue-50 border border-blue-200 text-xs text-blue-900">
          <strong>Getting started:</strong> Create your first knowledge note or decision record to populate your workspace timeline, graph, and activity feed.
        </div>
      )}

      {isLoading ? (
        <LoadingSpinner text="Loading recent activity..." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* Recent Notes */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h2 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                <BookOpen className="w-5 h-5 text-blue-600" />
                Recent Notes
              </h2>
              <Link to="/knowledge" className="text-sm font-medium text-blue-600 hover:text-blue-700 flex items-center gap-1">
                View all <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
            {recentNotes.length === 0 ? (
              <p className="text-sm text-slate-400 py-6 text-center">No knowledge notes recorded yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {recentNotes.map((item) => (
                  <Link
                    key={item.id}
                    to={`/knowledge/${item.id}`}
                    className="py-3 flex items-center justify-between hover:bg-slate-50 px-2 rounded-lg transition"
                  >
                    <div>
                      <h3 className="text-sm font-semibold text-slate-800">{item.title}</h3>
                      <p className="text-xs text-slate-400 mt-0.5">Version {item.version_number || 1}</p>
                    </div>
                    <span className="text-xs text-slate-400">
                      {new Date(item.updated_at).toLocaleDateString()}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* Authorized Activity Feed */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h2 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                <Activity className="w-5 h-5 text-indigo-600" />
                Recent Activity Feed ({activityFeed.length})
              </h2>
            </div>
            {activityFeed.length === 0 ? (
              <p className="text-sm text-slate-400 py-6 text-center">No authorized activity recorded yet.</p>
            ) : (
              <ul className="divide-y divide-slate-100" data-testid="activity-feed">
                {activityFeed.map((ev) => (
                  <li key={ev.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                    <div>
                      <span className="font-semibold text-slate-800">{ev.summary}</span>
                      <span className="text-slate-500 ml-2">by {ev.actor_name || 'User'}</span>
                    </div>
                    <time className="text-slate-400 shrink-0">
                      {new Date(ev.at).toLocaleString()}
                    </time>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
