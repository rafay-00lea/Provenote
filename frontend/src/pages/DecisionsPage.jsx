import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { GitBranch, Plus, Calendar, User, Search } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { decisionsApi } from '../api/decisions';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { EmptyState } from '../components/EmptyState';
import { Alert } from '../components/Alert';
import { DecisionStatusBadge } from '../components/Badge';

export function DecisionsPage() {
  const { user } = useAuth();
  const { activeWorkspace, isEditor } = useWorkspace();

  const [decisions, setDecisions] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Create Decision Modal State
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [question, setQuestion] = useState('');
  const [outcome, setOutcome] = useState('');
  const [rationale, setRationale] = useState('');
  const [decisionDate, setDecisionDate] = useState(new Date().toISOString().slice(0, 10));
  const [lifecycleStatus, setLifecycleStatus] = useState('active');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [createError, setCreateError] = useState(null);

  const fetchDecisions = useCallback(async () => {
    if (!activeWorkspace) return;
    setIsLoading(true);
    setError(null);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      const data = await decisionsApi.list(activeWorkspace.id, params);
      const items = Array.isArray(data) ? data : (data.items || []);
      setDecisions(items);
    } catch (err) {
      console.error('Failed to load decisions:', err);
      setError(err.response?.data?.detail || 'Failed to load decisions');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, statusFilter]);

  useEffect(() => {
    fetchDecisions();
  }, [fetchDecisions]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!question.trim()) {
      setCreateError('Decision question is required');
      return;
    }
    if (!outcome.trim()) {
      setCreateError('Selected outcome is required');
      return;
    }
    if (!rationale.trim()) {
      setCreateError('Rationale is required');
      return;
    }
    if (!decisionDate) {
      setCreateError('Decision date is required');
      return;
    }

    setIsSubmitting(true);
    setCreateError(null);

    const payload = {
      title: question.trim(),
      decision_question: question.trim(),
      selected_outcome: outcome.trim(),
      rationale: rationale.trim(),
      owner_id: user.id, // Current authenticated user is owner
      decision_date: new Date(decisionDate).toISOString(),
      status: lifecycleStatus,
    };

    try {
      await decisionsApi.create(activeWorkspace.id, payload);
      setSuccessMsg('Decision record created successfully!');
      setIsCreateOpen(false);
      setQuestion('');
      setOutcome('');
      setRationale('');
      setDecisionDate(new Date().toISOString().slice(0, 10));
      setLifecycleStatus('active');
      fetchDecisions();
    } catch (err) {
      console.error('Create decision failed:', err);
      setCreateError(err.response?.data?.detail || 'Failed to create decision');
    } finally {
      setIsSubmitting(false);
    }
  };

  const filteredDecisions = decisions.filter((d) => {
    if (!searchTerm.trim()) return true;
    const term = searchTerm.toLowerCase();
    const q = (d.decision_question || d.question || '').toLowerCase();
    const o = (d.selected_outcome || d.outcome || '').toLowerCase();
    const r = (d.rationale || '').toLowerCase();
    return q.includes(term) || o.includes(term) || r.includes(term);
  });

  if (!activeWorkspace) {
    return (
      <div className="p-8">
        <Alert type="warning" message="Select a workspace to view decision records." />
      </div>
    );
  }

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Decision Records</h1>
          <p className="text-slate-500 text-sm mt-0.5">
            Capture architectural decisions, trade-offs, and evidence provenance in {activeWorkspace.name}
          </p>
        </div>
        {isEditor && (
          <button
            type="button"
            onClick={() => {
              setCreateError(null);
              setIsCreateOpen(true);
            }}
            className="inline-flex items-center gap-2 px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-sm font-medium transition shadow-sm self-start sm:self-auto"
          >
            <Plus className="w-4 h-4" />
            New Decision
          </button>
        )}
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3 top-3 text-slate-400" />
          <input
            type="text"
            placeholder="Search decisions by question, outcome, or rationale..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500/20 focus:border-purple-500"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500/20"
        >
          <option value="">All Lifecycle Statuses</option>
          <option value="proposed">Proposed</option>
          <option value="active">Active</option>
          <option value="under_review">Under Review</option>
          <option value="superseded">Superseded</option>
          <option value="revoked">Revoked</option>
        </select>
      </div>

      {/* Decision Records List */}
      {isLoading ? (
        <LoadingSpinner text="Fetching decision records..." />
      ) : filteredDecisions.length === 0 ? (
        <EmptyState
          icon={GitBranch}
          title="No decision records found"
          description={
            searchTerm || statusFilter
              ? "No decisions match the selected filter."
              : "Record your first architectural decision with rationale and linked evidence."
          }
          action={
            isEditor && (
              <button
                type="button"
                onClick={() => setIsCreateOpen(true)}
                className="inline-flex items-center gap-2 px-3.5 py-2 bg-purple-600 text-white rounded-lg text-sm font-medium hover:bg-purple-700 transition"
              >
                <Plus className="w-4 h-4" /> Record Decision
              </button>
            )
          }
        />
      ) : (
        <div className="space-y-4">
          {filteredDecisions.map((decision) => (
            <Link
              key={decision.id}
              to={`/decisions/${decision.id}`}
              className="block p-5 bg-white rounded-xl border border-slate-200 hover:border-purple-300 hover:shadow-md transition group"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-3">
                  <DecisionStatusBadge status={decision.status || decision.lifecycle_status} />
                  <h3 className="text-base font-semibold text-slate-900 group-hover:text-purple-600 transition">
                    {decision.decision_question || decision.question || decision.title}
                  </h3>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <Calendar className="w-3.5 h-3.5" />
                  <span>
                    Decision Date:{' '}
                    {decision.decision_date
                      ? new Date(decision.decision_date).toLocaleDateString()
                      : 'N/A'}
                  </span>
                </div>
              </div>

              <div className="space-y-2 text-sm">
                <div>
                  <span className="font-semibold text-slate-700">Selected Outcome: </span>
                  <span className="text-slate-600">{decision.selected_outcome || decision.outcome}</span>
                </div>
                <div>
                  <span className="font-semibold text-slate-700">Rationale: </span>
                  <span className="text-slate-500 line-clamp-2">{decision.rationale}</span>
                </div>
              </div>

              <div className="flex items-center justify-between pt-3 mt-3 border-t border-slate-100 text-xs text-slate-400">
                <div className="flex items-center gap-1.5">
                  <User className="w-3.5 h-3.5 text-slate-400" />
                  <span>Owner: {decision.owner?.full_name || decision.owner?.email || 'Workspace Owner'}</span>
                </div>
                <div>Recorded: {new Date(decision.created_at).toLocaleString()}</div>
              </div>
            </Link>
          ))}
        </div>
      )}

      {/* Create Modal */}
      <Modal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} title="Record New Decision" maxWidth="max-w-2xl">
        <form onSubmit={handleCreate} className="space-y-4">
          {createError && <Alert type="error" message={createError} onClose={() => setCreateError(null)} />}

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Decision Question <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. Which database should be selected for the MVP?"
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-purple-500/20 focus:border-purple-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Selected Outcome <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
              placeholder="e.g. Adopt PostgreSQL with SQLModel and Alembic"
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-purple-500/20 focus:border-purple-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Rationale <span className="text-rose-500">*</span>
            </label>
            <textarea
              rows={4}
              required
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder="Explain the reasons, evaluation criteria, and trade-offs behind this decision..."
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-purple-500/20 focus:border-purple-500"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Decision Date <span className="text-rose-500">*</span>
              </label>
              <input
                type="date"
                required
                value={decisionDate}
                onChange={(e) => setDecisionDate(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-purple-500/20"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Lifecycle Status</label>
              <select
                value={lifecycleStatus}
                onChange={(e) => setLifecycleStatus(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-purple-500/20"
              >
                <option value="active">Active</option>
                <option value="proposed">Proposed</option>
                <option value="under_review">Under Review</option>
              </select>
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsCreateOpen(false)}
              className="px-4 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50"
            >
              {isSubmitting ? 'Recording...' : 'Record Decision'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
