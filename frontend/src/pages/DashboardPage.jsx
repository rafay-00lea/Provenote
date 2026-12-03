import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { BookOpen, GitBranch, Bot, AlertTriangle, ArrowRight, PlusCircle, CheckCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { knowledgeApi } from '../api/knowledge';
import { decisionsApi } from '../api/decisions';
import { reviewsApi } from '../api/reviews';
import { RoleBadge, DecisionStatusBadge } from '../components/Badge';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';

export function DashboardPage() {
  const { user } = useAuth();
  const { activeWorkspace, currentRole, isEditor } = useWorkspace();
  const [stats, setStats] = useState({ knowledgeCount: 0, decisionCount: 0, flagCount: 0 });
  const [recentKnowledge, setRecentKnowledge] = useState([]);
  const [recentDecisions, setRecentDecisions] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function fetchDashboardData() {
      if (!activeWorkspace) return;
      setIsLoading(true);
      setError(null);
      try {
        const [kData, dData, rData] = await Promise.all([
          knowledgeApi.list(activeWorkspace.id).catch(() => []),
          decisionsApi.list(activeWorkspace.id).catch(() => []),
          reviewsApi.list(activeWorkspace.id).catch(() => []),
        ]);

        const kItems = Array.isArray(kData) ? kData : (kData.items || []);
        const dItems = Array.isArray(dData) ? dData : (dData.items || []);
        const rItems = Array.isArray(rData) ? rData : (rData.items || []);

        setStats({
          knowledgeCount: kItems.length,
          decisionCount: dItems.length,
          flagCount: rItems.filter((f) => f.status === 'open').length,
        });

        setRecentKnowledge(kItems.slice(0, 5));
        setRecentDecisions(dItems.slice(0, 5));
      } catch (err) {
        console.error('Error fetching dashboard data:', err);
        setError('Failed to load dashboard metrics');
      } finally {
        setIsLoading(false);
      }
    }
    fetchDashboardData();
  }, [activeWorkspace]);

  if (!activeWorkspace) {
    return (
      <div className="p-8">
        <Alert type="warning" message="No active workspace selected. Please select or create a workspace." />
      </div>
    );
  }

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

      {/* Metrics Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm flex items-center gap-4">
          <div className="w-12 h-12 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center">
            <BookOpen className="w-6 h-6" />
          </div>
          <div>
            <div className="text-sm font-medium text-slate-500">Knowledge Items</div>
            <div className="text-2xl font-bold text-slate-900">{stats.knowledgeCount}</div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm flex items-center gap-4">
          <div className="w-12 h-12 rounded-lg bg-purple-50 text-purple-600 flex items-center justify-center">
            <GitBranch className="w-6 h-6" />
          </div>
          <div>
            <div className="text-sm font-medium text-slate-500">Decision Records</div>
            <div className="text-2xl font-bold text-slate-900">{stats.decisionCount}</div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm flex items-center gap-4">
          <div className="w-12 h-12 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center">
            <AlertTriangle className="w-6 h-6" />
          </div>
          <div>
            <div className="text-sm font-medium text-slate-500">Open Review Flags</div>
            <div className="text-2xl font-bold text-slate-900">{stats.flagCount}</div>
          </div>
        </div>
      </div>

      {isLoading ? (
        <LoadingSpinner text="Loading recent activity..." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* Recent Knowledge */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h2 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                <BookOpen className="w-5 h-5 text-blue-600" />
                Recent Knowledge Items
              </h2>
              <Link to="/knowledge" className="text-sm font-medium text-blue-600 hover:text-blue-700 flex items-center gap-1">
                View all <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
            {recentKnowledge.length === 0 ? (
              <p className="text-sm text-slate-400 py-6 text-center">No knowledge items recorded yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {recentKnowledge.map((item) => (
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
                      {new Date(item.created_at).toLocaleDateString()}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* Recent Decisions */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h2 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                <GitBranch className="w-5 h-5 text-purple-600" />
                Recent Decision Records
              </h2>
              <Link to="/decisions" className="text-sm font-medium text-blue-600 hover:text-blue-700 flex items-center gap-1">
                View all <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
            {recentDecisions.length === 0 ? (
              <p className="text-sm text-slate-400 py-6 text-center">No decisions recorded yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {recentDecisions.map((dec) => (
                  <Link
                    key={dec.id}
                    to={`/decisions/${dec.id}`}
                    className="py-3 flex items-center justify-between hover:bg-slate-50 px-2 rounded-lg transition"
                  >
                    <div>
                      <h3 className="text-sm font-semibold text-slate-800">{dec.question}</h3>
                      <p className="text-xs text-slate-500 mt-0.5 truncate max-w-xs">{dec.outcome}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <DecisionStatusBadge status={dec.lifecycle_status} />
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
