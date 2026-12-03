import { useState, useEffect, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ArrowLeft,
  GitBranch,
  Calendar,
  User,
  Clock,
  Link as LinkIcon,
  Plus,
  ExternalLink,
  ShieldCheck,
  History,
  Tag,
  CheckSquare,
} from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { decisionsApi } from '../api/decisions';
import { knowledgeApi } from '../api/knowledge';
import { tasksApi } from '../api/tasks';
import { gapsApi } from '../api/gaps';
import { evolutionApi } from '../api/evolution';
import { aiApi } from '../api/ai';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { DecisionStatusBadge, Badge } from '../components/Badge';
import { EvolutionTimeline } from '../components/EvolutionTimeline';
import { LinksPanel } from '../components/LinksPanel';

export function DecisionDetailPage() {
  const { id } = useParams();
  const { activeWorkspace, isEditor } = useWorkspace();

  const [decision, setDecision] = useState(null);
  const [evidenceList, setEvidenceList] = useState([]);
  const [auditHistory, setAuditHistory] = useState([]);
  const [workspaceKnowledge, setWorkspaceKnowledge] = useState([]);
  const [linkedTasks, setLinkedTasks] = useState([]);
  const [completeness, setCompleteness] = useState(null);
  const [evolution, setEvolution] = useState(null);
  const [activeTab, setActiveTab] = useState('overview');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Status Change State
  const [isUpdatingStatus, setIsUpdatingStatus] = useState(false);
  const [isSummaryOpen, setIsSummaryOpen] = useState(false);
  const [summaryData, setSummaryData] = useState(null);
  const [isSummarizing, setIsSummarizing] = useState(false);

  // Attach Evidence Modal State
  const [isAttachOpen, setIsAttachOpen] = useState(false);
  const [evidenceType, setEvidenceType] = useState('knowledge'); // 'knowledge' or 'external'
  const [selectedKnowledgeId, setSelectedKnowledgeId] = useState('');
  const [selectedVersion, setSelectedVersion] = useState(1);
  const [externalUrl, setExternalUrl] = useState('');
  const [snippet, setSnippet] = useState('');
  const [relationshipLabel, setRelationshipLabel] = useState('supports');
  const [isAttaching, setIsAttaching] = useState(false);
  const [attachError, setAttachError] = useState(null);

  const fetchDetail = useCallback(async () => {
    if (!activeWorkspace || !id) return;
    setIsLoading(true);
    setError(null);
    try {
      const [dData, eData, hData, kData, tData, cData, evoData] = await Promise.all([
        decisionsApi.get(activeWorkspace.id, id),
        decisionsApi.listEvidence(activeWorkspace.id, id).catch(() => []),
        decisionsApi.getHistory(activeWorkspace.id, id).catch(() => []),
        knowledgeApi.list(activeWorkspace.id).catch(() => []),
        tasksApi.listTasks(activeWorkspace.id, { source_type: 'decision', source_id: id }).catch(() => []),
        gapsApi.getDecisionCompleteness(activeWorkspace.id, id).catch(() => null),
        evolutionApi.getDecisionEvolution(activeWorkspace.id, id).catch(() => null),
      ]);

      setDecision(dData);
      setEvidenceList(Array.isArray(eData) ? eData : []);
      setAuditHistory(Array.isArray(hData) ? hData : []);
      setWorkspaceKnowledge(Array.isArray(kData) ? kData : (kData.items || []));
      setLinkedTasks(Array.isArray(tData) ? tData : []);
      setCompleteness(cData);
      setEvolution(evoData);
    } catch (err) {
      console.error('Failed to load decision detail:', err);
      setError(err.response?.data?.detail || 'Failed to load decision record');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, id]);

  useEffect(() => {
    fetchDetail();
  }, [fetchDetail]);

  const handleStatusChange = async (newStatus) => {
    setIsUpdatingStatus(true);
    try {
      const updated = await decisionsApi.updateStatus(activeWorkspace.id, id, newStatus);
      setDecision(updated);
      setSuccessMsg(`Status updated to ${newStatus}`);
      // Refresh audit history & evolution timeline
      const [hData, evoData] = await Promise.all([
        decisionsApi.getHistory(activeWorkspace.id, id).catch(() => []),
        evolutionApi.getDecisionEvolution(activeWorkspace.id, id).catch(() => null),
      ]);
      setAuditHistory(Array.isArray(hData) ? hData : []);
      setEvolution(evoData);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to update status');
    } finally {
      setIsUpdatingStatus(false);
    }
  };

  const handleConvertToTask = async () => {
    try {
      await tasksApi.createTaskFromSource(activeWorkspace.id, {
        source_type: 'decision',
        source_id: id,
        title: `Action: ${decision.title || decision.decision_question}`,
      });
      setSuccessMsg('Follow-up task created and linked to this decision.');
      await fetchDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create task from decision');
    }
  };

  const handleAttachEvidence = async (e) => {
    e.preventDefault();
    setIsAttaching(true);
    setAttachError(null);

    const payload = {
      relationship_label: relationshipLabel,
      evidence_description: snippet.trim() || 'Linked evidence reference',
    };

    if (evidenceType === 'knowledge') {
      if (!selectedKnowledgeId) {
        setAttachError('Please select a knowledge item');
        setIsAttaching(false);
        return;
      }
      payload.knowledge_version_id = selectedKnowledgeId;
    } else {
      if (!externalUrl.trim()) {
        setAttachError('External URL is required');
        setIsAttaching(false);
        return;
      }
      payload.external_url = externalUrl.trim();
    }

    try {
      await decisionsApi.attachEvidence(activeWorkspace.id, id, payload);
      setSuccessMsg('Evidence attached successfully!');
      setIsAttachOpen(false);
      setSelectedKnowledgeId('');
      setExternalUrl('');
      setSnippet('');
      setRelationshipLabel('supports');
      fetchDetail();
    } catch (err) {
      console.error('Failed to attach evidence:', err);
      setAttachError(err.response?.data?.detail || 'Failed to attach evidence');
    } finally {
      setIsAttaching(false);
    }
  };

  const handleSummarizeDecision = async () => {
    setIsSummaryOpen(true);
    setIsSummarizing(true);
    setSummaryData(null);
    try {
      const res = await aiApi.summarize(activeWorkspace.id, {
        scope_type: 'decision',
        scope_id: decision.id,
      });
      setSummaryData(res);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate AI summary');
      setIsSummaryOpen(false);
    } finally {
      setIsSummarizing(false);
    }
  };

  if (isLoading) {
    return (
      <div className="p-8">
        <LoadingSpinner text="Loading decision details..." />
      </div>
    );
  }

  if (error || !decision) {
    return (
      <div className="p-8 max-w-4xl mx-auto space-y-4">
        <Alert type="error" message={error || 'Decision record not found'} />
        <Link to="/decisions" className="inline-flex items-center gap-2 text-sm text-purple-600 hover:underline">
          <ArrowLeft className="w-4 h-4" /> Back to Decision Records
        </Link>
      </div>
    );
  }

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      {/* Top Navigation */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <Link
          to="/decisions"
          className="inline-flex items-center gap-2 text-sm font-medium text-slate-500 hover:text-slate-800 transition"
        >
          <ArrowLeft className="w-4 h-4" /> Back to Decision Records
        </Link>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={handleSummarizeDecision}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 text-xs font-semibold transition"
          >
            Summarize (AI)
          </button>
          {isEditor && (
            <>
              <button
                type="button"
                onClick={handleConvertToTask}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 text-xs font-semibold transition"
              >
                <CheckSquare className="w-3.5 h-3.5" /> Convert to Task
              </button>
              <div className="flex items-center gap-2 text-sm">
                <span className="text-slate-500 font-medium">Status:</span>
                <select
                  value={decision.status || decision.lifecycle_status}
                  disabled={isUpdatingStatus}
                  onChange={(e) => handleStatusChange(e.target.value)}
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold focus:ring-2 focus:ring-purple-500/20"
                >
                  <option value="active">Active</option>
                  <option value="proposed">Proposed</option>
                  <option value="under_review">Under Review</option>
                  <option value="superseded">Superseded</option>
                  <option value="revoked">Revoked</option>
                </select>
              </div>
            </>
          )}
        </div>
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      <div className="flex items-center gap-2 border-b border-slate-200 pb-2" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'overview'}
          onClick={() => setActiveTab('overview')}
          className={`px-4 py-1.5 rounded-lg text-sm font-medium transition ${
            activeTab === 'overview'
              ? 'bg-purple-600 text-white'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          Overview
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'evolution'}
          onClick={() => setActiveTab('evolution')}
          className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg text-sm font-medium transition ${
            activeTab === 'evolution'
              ? 'bg-purple-600 text-white'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          <History className="w-4 h-4" /> Evolution ({evolution?.events?.length || 0})
        </button>
      </div>

      {activeTab === 'evolution' ? (
        <EvolutionTimeline
          events={evolution?.events || []}
          hasHistoryBeyondInitial={Boolean(evolution?.has_history_beyond_initial)}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Main Content Pane */}
        <div className="lg:col-span-2 space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-6 md:p-8 space-y-6 shadow-sm">
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <DecisionStatusBadge status={decision.status || decision.lifecycle_status} />
              <span className="text-xs text-slate-400">ID: {decision.id}</span>
            </div>
            <h1 className="text-2xl font-bold text-slate-900">
              {decision.decision_question || decision.question || decision.title}
            </h1>

            {/* Core Outcome & Rationale */}
            <div className="p-4 rounded-xl bg-purple-50/50 border border-purple-100 space-y-1">
              <h2 className="text-xs font-bold uppercase tracking-wider text-purple-900">Selected Outcome</h2>
              <p className="text-base font-semibold text-purple-950">
                {decision.selected_outcome || decision.outcome}
              </p>
            </div>

            <div>
              <h2 className="text-sm font-semibold text-slate-800 mb-2">Rationale & Trade-offs</h2>
              <div className="prose max-w-none text-slate-700 whitespace-pre-wrap text-sm leading-relaxed font-sans bg-slate-50 p-4 rounded-lg border border-slate-100">
                {decision.rationale}
              </div>
            </div>

            {/* Decision Provenance Metadata */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-6 border-t border-slate-100 text-xs text-slate-600">
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <User className="w-4 h-4 text-slate-400" />
                  <span>
                    <strong>Owner:</strong>{' '}
                    {decision.owner?.full_name || decision.owner?.email || 'Workspace Owner'}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <Calendar className="w-4 h-4 text-slate-400" />
                  <span>
                    <strong>Decision Date:</strong>{' '}
                    {decision.decision_date ? new Date(decision.decision_date).toLocaleDateString() : 'N/A'}
                  </span>
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-slate-400" />
                  <span>
                    <strong>Creator:</strong>{' '}
                    {decision.creator?.full_name || decision.creator?.email || 'System'}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <Clock className="w-4 h-4 text-slate-400" />
                  <span>
                    <strong>Recorded At:</strong> {new Date(decision.created_at).toLocaleString()}
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Linked Evidence Section */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <LinkIcon className="w-5 h-5 text-indigo-600" />
                <h2 className="text-base font-semibold text-slate-900">
                  Linked Evidence Provenance ({evidenceList.length})
                </h2>
              </div>
              {isEditor && (
                <button
                  type="button"
                  onClick={() => {
                    setAttachError(null);
                    setIsAttachOpen(true);
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 rounded-lg text-xs font-semibold transition"
                >
                  <Plus className="w-3.5 h-3.5" /> Attach Evidence
                </button>
              )}
            </div>

            {evidenceList.length === 0 ? (
              <p className="text-sm text-slate-400 py-4 text-center">
                No evidence references linked to this decision yet.
              </p>
            ) : (
              <div className="space-y-3">
                {evidenceList.map((ev) => (
                  <div
                    key={ev.id}
                    className="p-4 rounded-lg border border-slate-200 bg-slate-50/50 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <div className="flex items-center gap-2">
                        <Badge variant="purple" size="xs">
                          {ev.relationship_label || 'supports'}
                        </Badge>
                        {ev.knowledge_item_title || ev.knowledge_item ? (
                          <Link
                            to={`/knowledge/${ev.knowledge_version_id || ev.knowledge_item?.id}`}
                            className="text-sm font-semibold text-blue-600 hover:underline flex items-center gap-1"
                          >
                            {ev.knowledge_item_title || ev.knowledge_item?.title}
                            <span className="text-xs text-slate-400">
                              (v{ev.version_number || ev.knowledge_version_number || 1})
                            </span>
                          </Link>
                        ) : ev.external_url ? (
                          <a
                            href={ev.external_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-sm font-semibold text-blue-600 hover:underline flex items-center gap-1"
                          >
                            <ExternalLink className="w-3.5 h-3.5" /> {ev.external_url}
                          </a>
                        ) : (
                          <span className="text-sm font-semibold text-slate-700">Internal Reference</span>
                        )}
                      </div>
                      <span className="text-xs text-slate-400">
                        {new Date(ev.created_at).toLocaleString()}
                      </span>
                    </div>

                    {(ev.evidence_description || ev.snippet) && (
                      <blockquote className="text-xs text-slate-600 pl-3 border-l-2 border-indigo-300 italic">
                        "{ev.evidence_description || ev.snippet}"
                      </blockquote>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Linked Follow-Up Tasks (FR-097) */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <CheckSquare className="w-5 h-5 text-emerald-600" />
              Linked Tasks ({linkedTasks.length})
            </h2>
            {linkedTasks.length === 0 ? (
              <p className="text-xs text-slate-400">No tasks converted from this decision yet.</p>
            ) : (
              <ul className="space-y-2">
                {linkedTasks.map((t) => (
                  <li key={t.id} className="flex items-center justify-between p-2.5 rounded-lg border border-slate-100 bg-slate-50 text-sm">
                    <Link to={`/tasks/${t.id}`} className="font-medium text-blue-600 hover:underline">
                      {t.title}
                    </Link>
                    <Badge variant={t.status === 'done' ? 'success' : 'default'} size="xs">
                      {t.status}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <LinksPanel
            workspaceId={activeWorkspace?.id}
            entityType="decision"
            entityId={decision.id}
            isEditor={isEditor}
            availableTargets={workspaceKnowledge.map((k) => ({
              type: 'note',
              id: k.root_item_id || k.id,
              title: k.title,
            }))}
          />
        </div>

        {/* Sidebar: Audit History */}
        <div className="space-y-6">
          {completeness && (
            <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Decision Completeness</h2>
                <Badge variant={completeness.is_complete ? 'success' : 'warning'} size="xs">
                  {completeness.is_complete ? 'Complete' : `${completeness.missing_elements?.length || 0} missing`}
                </Badge>
              </div>
              <ul className="space-y-1.5 text-xs">
                <li className={completeness.has_rationale ? 'text-emerald-700' : 'text-rose-700 font-medium'}>
                  {completeness.has_rationale ? '✓ Rationale provided' : '✗ Missing rationale'}
                </li>
                <li className={completeness.has_evidence ? 'text-emerald-700' : 'text-rose-700 font-medium'}>
                  {completeness.has_evidence ? '✓ Evidence linked' : '✗ Missing evidence'}
                </li>
                <li className={completeness.has_owner ? 'text-emerald-700' : 'text-rose-700 font-medium'}>
                  {completeness.has_owner ? '✓ Owner assigned' : '✗ Missing owner'}
                </li>
                <li className={completeness.has_review_date ? 'text-emerald-700' : 'text-rose-700 font-medium'}>
                  {completeness.has_review_date ? '✓ Review date set' : '✗ Missing review date'}
                </li>
              </ul>
            </div>
          )}

          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <History className="w-4 h-4 text-slate-700" />
              Audit Log & History ({auditHistory.length})
            </h2>
            <p className="text-xs text-slate-500">
              Immutable audit records generated whenever decisions or status change.
            </p>

            {auditHistory.length === 0 ? (
              <p className="text-xs text-slate-400 py-3 text-center">No change audit logs recorded.</p>
            ) : (
              <div className="space-y-3">
                {auditHistory.map((audit) => (
                  <div key={audit.id} className="p-3 rounded-lg border border-slate-100 bg-slate-50 text-xs space-y-1">
                    <div className="flex items-center justify-between font-semibold text-slate-800">
                      <span>Action: {audit.action || 'UPDATE'}</span>
                      <span className="text-slate-400 font-normal">
                        {new Date(audit.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>
                    {audit.field_changed && (
                      <div className="text-slate-600">
                        Field: <span className="font-mono text-purple-700">{audit.field_changed}</span>
                      </div>
                    )}
                    {audit.old_value && (
                      <div className="text-slate-500">
                        From: <span className="line-through">{audit.old_value}</span> &rarr; {audit.new_value}
                      </div>
                    )}
                    <div className="text-slate-400 text-[10px]">
                      By: {audit.user?.full_name || audit.user?.email || 'User'}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
      )}

      {/* Attach Evidence Modal */}
      <Modal isOpen={isAttachOpen} onClose={() => setIsAttachOpen(false)} title="Attach Evidence Reference" maxWidth="max-w-xl">
        <form onSubmit={handleAttachEvidence} className="space-y-4">
          {attachError && <Alert type="error" message={attachError} onClose={() => setAttachError(null)} />}

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Evidence Source Type</label>
            <div className="flex gap-4">
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="radio"
                  name="evType"
                  value="knowledge"
                  checked={evidenceType === 'knowledge'}
                  onChange={() => setEvidenceType('knowledge')}
                />
                Knowledge Item in Workspace
              </label>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="radio"
                  name="evType"
                  value="external"
                  checked={evidenceType === 'external'}
                  onChange={() => setEvidenceType('external')}
                />
                External URL Reference
              </label>
            </div>
          </div>

          {evidenceType === 'knowledge' ? (
            <div className="space-y-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Select Knowledge Item <span className="text-rose-500">*</span>
                </label>
                <select
                  required
                  value={selectedKnowledgeId}
                  onChange={(e) => {
                    setSelectedKnowledgeId(e.target.value);
                    const k = workspaceKnowledge.find((item) => item.id === e.target.value);
                    if (k) setSelectedVersion(k.version_number || 1);
                  }}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500/20"
                >
                  <option value="">Select an item...</option>
                  {workspaceKnowledge.map((k) => (
                    <option key={k.id} value={k.id}>
                      {k.title} (v{k.version_number || 1})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Knowledge Version</label>
                <input
                  type="number"
                  min="1"
                  value={selectedVersion}
                  onChange={(e) => setSelectedVersion(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                />
              </div>
            </div>
          ) : (
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                External URL <span className="text-rose-500">*</span>
              </label>
              <input
                type="url"
                required
                value={externalUrl}
                onChange={(e) => setExternalUrl(e.target.value)}
                placeholder="https://github.com/org/repo/issues/42"
                className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>
          )}

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Relationship Label</label>
            <select
              value={relationshipLabel}
              onChange={(e) => setRelationshipLabel(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
            >
              <option value="supports">supports</option>
              <option value="refutes">refutes</option>
              <option value="context">context</option>
              <option value="supersedes">supersedes</option>
              <option value="implements">implements</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Evidence Snippet / Quote</label>
            <textarea
              rows={3}
              value={snippet}
              onChange={(e) => setSnippet(e.target.value)}
              placeholder="Paste relevant quote or excerpt..."
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsAttachOpen(false)}
              className="px-4 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isAttaching}
              className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50"
            >
              {isAttaching ? 'Attaching...' : 'Attach Evidence'}
            </button>
          </div>
        </form>
      </Modal>

      {/* AI Summary Modal (FR-069) */}
      <Modal isOpen={isSummaryOpen} onClose={() => setIsSummaryOpen(false)} title="AI-Generated Summary" maxWidth="max-w-xl">
        {isSummarizing ? (
          <LoadingSpinner text="Generating cited AI summary..." />
        ) : summaryData ? (
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <Badge variant="primary" size="xs">{summaryData.label || 'AI-generated summary'}</Badge>
              {summaryData.validated_sources && (
                <Badge variant="success" size="xs">Validated sources</Badge>
              )}
            </div>
            <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-800 whitespace-pre-wrap">
              {summaryData.summary}
            </div>
            {summaryData.citations?.length > 0 && (
              <div className="space-y-1.5 text-xs">
                <div className="font-semibold text-slate-700">Citations:</div>
                {summaryData.citations.map((c) => (
                  <Link key={c.id} to={`/decisions/${c.id}`} className="block text-blue-600 hover:underline">
                    {c.title}
                  </Link>
                ))}
              </div>
            )}
          </div>
        ) : null}
      </Modal>
    </div>
  );
}
