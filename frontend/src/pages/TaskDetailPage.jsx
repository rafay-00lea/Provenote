import { useState, useEffect, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ArrowLeft, ExternalLink, History, RefreshCw, Clock } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { tasksApi } from '../api/tasks';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';

export function TaskDetailPage() {
  const { id } = useParams();
  const { activeWorkspace, isEditor } = useWorkspace();

  const [task, setTask] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);
  const [isSyncing, setIsSyncing] = useState(false);

  const loadTask = useCallback(async () => {
    if (!activeWorkspace || !id) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await tasksApi.getTask(activeWorkspace.id, id);
      setTask(data);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load task');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, id]);

  useEffect(() => {
    loadTask();
  }, [loadTask]);

  const handleStatusChange = async (nextStatus) => {
    try {
      await tasksApi.updateTaskStatus(activeWorkspace.id, id, nextStatus);
      setSuccessMsg(`Status updated to ${nextStatus}`);
      await loadTask();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to update status');
    }
  };

  const handleChecklistSync = async (direction) => {
    setIsSyncing(true);
    setError(null);
    try {
      const res = await tasksApi.syncChecklist(activeWorkspace.id, id, direction);
      setSuccessMsg(
        res.changed
          ? `Checklist synchronized (${res.synced_direction}) -> Note v${res.note_version}`
          : 'Already in sync with latest note version'
      );
      await loadTask();
    } catch (err) {
      setError(err.response?.data?.detail || 'Checklist sync failed');
    } finally {
      setIsSyncing(false);
    }
  };

  if (isLoading) return <LoadingSpinner text="Loading task details..." />;
  if (!task) return <Alert type="error" message={error || 'Task not found'} />;

  const sourceLink =
    task.source_type === 'note' && task.source_id
      ? `/knowledge/${task.source_id}`
      : task.source_type === 'decision' && task.source_id
        ? `/decisions/${task.source_id}`
        : task.source_type === 'review'
          ? '/reviews'
          : null;

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <Link to="/tasks" className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900">
          <ArrowLeft className="w-4 h-4" /> Back to Tasks
        </Link>

        {isEditor && (
          <div className="flex items-center gap-2">
            <select
              aria-label="Task status"
              value={task.status}
              onChange={(e) => handleStatusChange(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm font-medium"
            >
              <option value="todo">To Do</option>
              <option value="in_progress">In Progress</option>
              <option value="blocked">Blocked</option>
              <option value="done">Done</option>
            </select>
          </div>
        )}
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div className="flex items-center gap-2 flex-wrap">
          <Badge variant="primary">{task.status}</Badge>
          <Badge variant="default">{task.priority}</Badge>
          {task.is_overdue ? (
            <Badge variant="danger">Overdue</Badge>
          ) : task.is_due_soon ? (
            <Badge variant="warning">Due soon</Badge>
          ) : null}
        </div>

        <h1 className="text-2xl font-bold text-slate-900">{task.title}</h1>
        {task.description && <p className="text-sm text-slate-700 whitespace-pre-wrap">{task.description}</p>}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-4 border-t border-slate-100 text-xs text-slate-600">
          <div>
            <strong>Source:</strong>{' '}
            {sourceLink ? (
              <Link to={sourceLink} className="inline-flex items-center gap-1 text-blue-600 hover:underline font-medium">
                {task.source_title || task.source_type}
                {task.source_version ? ` (v${task.source_version})` : ''}
                <ExternalLink className="w-3 h-3" />
              </Link>
            ) : (
              task.source_type
            )}
          </div>
          <div>
            <strong>Project:</strong>{' '}
            {task.project_id ? (
              <Link to={`/projects/${task.project_id}`} className="text-blue-600 hover:underline font-medium">
                {task.project_name || 'View Project'}
              </Link>
            ) : (
              'None'
            )}
          </div>
          <div>
            <strong>Assignee:</strong> {task.assignee_name || 'Unassigned'}
          </div>
          <div className="flex items-center gap-1">
            <Clock className="w-3.5 h-3.5 text-slate-400" />
            <strong>Due:</strong> {task.due_date ? new Date(task.due_date).toLocaleDateString() : 'None'}
          </div>
        </div>

        {isEditor && task.source_type === 'note' && task.source_id && (
          <div className="pt-3 border-t border-slate-100 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={isSyncing}
              onClick={() => handleChecklistSync('task_to_note')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-xs font-medium transition"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Sync Task State to Note Checklist (New Version)
            </button>
            <button
              type="button"
              disabled={isSyncing}
              onClick={() => handleChecklistSync('note_to_task')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-medium transition"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Pull Checklist State from Latest Note
            </button>
          </div>
        )}
      </div>

      {/* Task Event History (FR-105) */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <History className="w-4 h-4 text-slate-600" />
          Task History ({task.events?.length || 0})
        </h2>
        <ul className="space-y-2 text-xs">
          {(task.events || []).map((ev) => (
            <li key={ev.id} className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 border border-slate-100">
              <div>
                <span className="font-semibold text-slate-800">{ev.event}</span>
                {ev.from_value || ev.to_value ? (
                  <span className="text-slate-600 ml-2">
                    {ev.from_value ? `${ev.from_value} → ` : ''}{ev.to_value}
                  </span>
                ) : null}
                <span className="text-slate-400 ml-2">by {ev.actor_name || ev.actor_id}</span>
              </div>
              <span className="text-slate-400">{new Date(ev.at).toLocaleString()}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
