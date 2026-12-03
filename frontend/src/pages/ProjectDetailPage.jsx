import { useState, useEffect, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ArrowLeft, Link as LinkIcon, Plus, AlertTriangle, CheckSquare } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { tasksApi } from '../api/tasks';
import { knowledgeApi } from '../api/knowledge';
import { decisionsApi } from '../api/decisions';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';
import { TaskSuggestionPanel } from '../components/TaskSuggestionPanel';

export function ProjectDetailPage() {
  const { id } = useParams();
  const { activeWorkspace, isEditor } = useWorkspace();

  const [project, setProject] = useState(null);
  const [notes, setNotes] = useState([]);
  const [decisions, setDecisions] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);
  const [busySuggestionId, setBusySuggestionId] = useState(null);

  const [isLinkOpen, setIsLinkOpen] = useState(false);
  const [linkType, setLinkType] = useState('note');
  const [linkEntityId, setLinkEntityId] = useState('');

  const loadDetail = useCallback(async () => {
    if (!activeWorkspace || !id) return;
    setIsLoading(true);
    setError(null);
    try {
      const [pData, nData, dData] = await Promise.all([
        tasksApi.getProject(activeWorkspace.id, id),
        knowledgeApi.list(activeWorkspace.id).catch(() => []),
        decisionsApi.list(activeWorkspace.id).catch(() => []),
      ]);
      setProject(pData);
      setNotes(Array.isArray(nData) ? nData : (nData?.items || []));
      setDecisions(Array.isArray(dData) ? dData : []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load project');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, id]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleAcceptSuggestion = async (suggestionId) => {
    setBusySuggestionId(suggestionId);
    try {
      await tasksApi.acceptSuggestion(activeWorkspace.id, suggestionId, { project_id: id });
      setSuccessMsg('Suggested task accepted and added to project.');
      await loadDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to accept suggestion');
    } finally {
      setBusySuggestionId(null);
    }
  };

  const handleRejectSuggestion = async (suggestionId) => {
    setBusySuggestionId(suggestionId);
    try {
      await tasksApi.rejectSuggestion(activeWorkspace.id, suggestionId);
      setSuccessMsg('Suggestion rejected.');
      await loadDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to reject suggestion');
    } finally {
      setBusySuggestionId(null);
    }
  };

  const handleAttachLink = async (e) => {
    e.preventDefault();
    if (!linkEntityId) return;
    try {
      await tasksApi.linkProjectEntity(activeWorkspace.id, id, {
        entity_type: linkType,
        entity_id: linkEntityId,
      });
      setIsLinkOpen(false);
      setLinkEntityId('');
      setSuccessMsg('Record linked to project.');
      await loadDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to link record');
    }
  };

  if (isLoading) return <LoadingSpinner text="Loading project details..." />;
  if (!project) return <Alert type="error" message={error || 'Project not found'} />;

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <Link to="/projects" className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900">
          <ArrowLeft className="w-4 h-4" /> Back to Projects
        </Link>
        {isEditor && (
          <button
            type="button"
            onClick={() => setIsLinkOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold"
          >
            <Plus className="w-3.5 h-3.5" /> Link Note / Decision
          </button>
        )}
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Overview & Progress Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2">
            <Badge variant={project.status === 'completed' ? 'success' : 'primary'}>
              {project.status}
            </Badge>
            {project.open_review_count > 0 && (
              <Badge variant="warning">
                <AlertTriangle className="w-3 h-3" /> {project.open_review_count} Open Reviews
              </Badge>
            )}
          </div>
          <span className="text-sm font-semibold text-slate-800">
            Progress: {project.done_tasks}/{project.total_tasks} tasks ({project.progress_percent}%)
          </span>
        </div>

        <h1 className="text-2xl font-bold text-slate-900">{project.name}</h1>
        {project.goal && <p className="text-sm text-slate-600">{project.goal}</p>}

        <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
          <div
            className="h-full bg-indigo-600 transition-all"
            style={{ width: `${project.progress_percent}%` }}
          />
        </div>
      </div>

      {/* Breakdown Suggestions (FR-100) */}
      {(project.suggested_tasks?.length || 0) > 0 && (
        <TaskSuggestionPanel
          title="Suggested Milestone / Task Breakdown"
          suggestions={project.suggested_tasks}
          isEditor={isEditor}
          busyId={busySuggestionId}
          onAccept={handleAcceptSuggestion}
          onReject={handleRejectSuggestion}
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Grouped Tasks */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
            <CheckSquare className="w-4 h-4 text-blue-600" />
            Project Tasks ({project.tasks?.length || 0})
          </h2>
          {(project.tasks?.length || 0) === 0 ? (
            <p className="text-xs text-slate-400">No tasks assigned to this project yet.</p>
          ) : (
            <ul className="space-y-2">
              {project.tasks.map((t) => (
                <li key={t.id} className="flex items-center justify-between p-2.5 rounded-lg border border-slate-100 bg-slate-50/70 text-sm">
                  <Link to={`/tasks/${t.id}`} className="font-medium text-slate-800 hover:text-blue-600">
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

        {/* Linked Notes & Decisions */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
            <LinkIcon className="w-4 h-4 text-indigo-600" />
            Linked Notes & Decisions ({project.linked_items?.length || 0})
          </h2>
          {(project.linked_items?.length || 0) === 0 ? (
            <p className="text-xs text-slate-400">No linked knowledge or decision records yet.</p>
          ) : (
            <ul className="space-y-2">
              {project.linked_items.map((item) => (
                <li key={item.id} className="flex items-center justify-between p-2.5 rounded-lg border border-slate-100 bg-slate-50/70 text-sm">
                  <Link
                    to={item.entity_type === 'note' ? `/knowledge/${item.entity_id}` : `/decisions/${item.entity_id}`}
                    className="font-medium text-blue-600 hover:underline"
                  >
                    {item.title || item.entity_id}
                  </Link>
                  <div className="flex items-center gap-1.5">
                    <Badge variant={item.entity_type === 'decision' ? 'purple' : 'primary'} size="xs">
                      {item.entity_type}
                    </Badge>
                    {item.open_review_count > 0 && (
                      <Badge variant="warning" size="xs">
                        {item.open_review_count} review
                      </Badge>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <Modal isOpen={isLinkOpen} onClose={() => setIsLinkOpen(false)} title="Link Note or Decision">
        <form onSubmit={handleAttachLink} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Type</label>
            <select
              value={linkType}
              onChange={(e) => {
                setLinkType(e.target.value);
                setLinkEntityId('');
              }}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="note">Knowledge Note</option>
              <option value="decision">Decision Record</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Record</label>
            <select
              required
              value={linkEntityId}
              onChange={(e) => setLinkEntityId(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="">Select record...</option>
              {(linkType === 'note' ? notes : decisions).map((rec) => (
                <option key={rec.id} value={rec.id}>{rec.title}</option>
              ))}
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setIsLinkOpen(false)} className="px-4 py-2 text-sm text-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg font-medium">
              Link
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
