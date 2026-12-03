import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import {
  CheckSquare,
  Plus,
  LayoutGrid,
  List,
  Clock,
  AlertCircle,
  ExternalLink,
} from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { tasksApi } from '../api/tasks';
import { workspaceApi } from '../api/workspaces';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';
import { EmptyState } from '../components/EmptyState';

const COLUMNS = [
  { key: 'todo', label: 'To Do', badgeVariant: 'default' },
  { key: 'in_progress', label: 'In Progress', badgeVariant: 'primary' },
  { key: 'blocked', label: 'Blocked', badgeVariant: 'danger' },
  { key: 'done', label: 'Done', badgeVariant: 'success' },
];

const PRIORITY_VARIANT = {
  low: 'default',
  medium: 'primary',
  high: 'warning',
  urgent: 'danger',
};

export function TasksPage() {
  const { activeWorkspace, isEditor } = useWorkspace();

  const [tasks, setTasks] = useState([]);
  const [projects, setProjects] = useState([]);
  const [members, setMembers] = useState([]);
  const [reminders, setReminders] = useState([]);
  const [viewMode, setViewMode] = useState('kanban'); // 'kanban' | 'list'
  const [statusFilter, setStatusFilter] = useState('');
  const [projectFilter, setProjectFilter] = useState('');
  const [assigneeFilter, setAssigneeFilter] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [draggedTaskId, setDraggedTaskId] = useState(null);

  // Create modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [newPriority, setNewPriority] = useState('medium');
  const [newProjectId, setNewProjectId] = useState('');
  const [newAssigneeId, setNewAssigneeId] = useState('');
  const [newDueDate, setNewDueDate] = useState('');
  const [isCreating, setIsCreating] = useState(false);

  const loadData = useCallback(async () => {
    if (!activeWorkspace) return;
    setIsLoading(true);
    setError(null);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      if (projectFilter) params.project_id = projectFilter;
      if (assigneeFilter) params.assignee_id = assigneeFilter;

      const [tData, pData, wsDetail, rData] = await Promise.all([
        tasksApi.listTasks(activeWorkspace.id, params),
        tasksApi.listProjects(activeWorkspace.id).catch(() => []),
        workspaceApi.get(activeWorkspace.id).catch(() => ({ members: [] })),
        tasksApi.getReminders(activeWorkspace.id, 3).catch(() => []),
      ]);
      setTasks(Array.isArray(tData) ? tData : []);
      setProjects(Array.isArray(pData) ? pData : []);
      setMembers(Array.isArray(wsDetail?.members) ? wsDetail.members : []);
      setReminders(Array.isArray(rData) ? rData : []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load tasks');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, statusFilter, projectFilter, assigneeFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleStatusChange = async (taskId, nextStatus) => {
    try {
      await tasksApi.updateTaskStatus(activeWorkspace.id, taskId, nextStatus);
      await loadData();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to update task status');
    }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setIsCreating(true);
    setError(null);
    try {
      await tasksApi.createTask(activeWorkspace.id, {
        title: newTitle.trim(),
        description: newDescription,
        priority: newPriority,
        project_id: newProjectId || null,
        assignee_id: newAssigneeId || null,
        due_date: newDueDate ? new Date(newDueDate).toISOString() : null,
      });
      setIsCreateOpen(false);
      setNewTitle('');
      setNewDescription('');
      setNewPriority('medium');
      setNewProjectId('');
      setNewAssigneeId('');
      setNewDueDate('');
      await loadData();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create task');
    } finally {
      setIsCreating(false);
    }
  };

  if (!activeWorkspace) {
    return <EmptyState title="No workspace selected" description="Select a workspace to view tasks." />;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <CheckSquare className="w-6 h-6 text-blue-600" />
            Tasks & Action Items
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Track action items linked to notes, decisions, and reviews.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5">
            <button
              type="button"
              onClick={() => setViewMode('kanban')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition ${
                viewMode === 'kanban' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <LayoutGrid className="w-3.5 h-3.5" /> Kanban
            </button>
            <button
              type="button"
              onClick={() => setViewMode('list')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition ${
                viewMode === 'list' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <List className="w-3.5 h-3.5" /> List
            </button>
          </div>

          {isEditor && (
            <button
              type="button"
              onClick={() => setIsCreateOpen(true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition shadow-sm"
            >
              <Plus className="w-4 h-4" /> New Task
            </button>
          )}
        </div>
      </div>

      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Due Soon In-App Reminders */}
      {reminders.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-amber-900">
            <AlertCircle className="w-5 h-5 text-amber-600 shrink-0" />
            <div>
              <p className="text-sm font-semibold">
                {reminders.length} task{reminders.length > 1 ? 's' : ''} due within 3 days
              </p>
              <p className="text-xs text-amber-700">
                {reminders.map((r) => r.title).join(' • ')}
              </p>
            </div>
          </div>
          <Badge variant="warning" size="sm">
            Due soon ({reminders.length})
          </Badge>
        </div>
      )}

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center gap-3">
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
        >
          <option value="">All Statuses</option>
          {COLUMNS.map((c) => (
            <option key={c.key} value={c.key}>{c.label}</option>
          ))}
        </select>

        <select
          aria-label="Filter by project"
          value={projectFilter}
          onChange={(e) => setProjectFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
        >
          <option value="">All Projects</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>

        <select
          aria-label="Filter by assignee"
          value={assigneeFilter}
          onChange={(e) => setAssigneeFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
        >
          <option value="">All Assignees</option>
          {members.map((m) => (
            <option key={m.user_id} value={m.user_id}>
              {m.user_full_name || m.user_email}
            </option>
          ))}
        </select>
      </div>

      {isLoading ? (
        <LoadingSpinner text="Loading workspace tasks..." />
      ) : tasks.length === 0 ? (
        <EmptyState
          icon={CheckSquare}
          title="No tasks found"
          description="Create a task or convert an action item from a note or decision."
        />
      ) : viewMode === 'kanban' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {COLUMNS.map((col) => {
            const colTasks = tasks.filter((t) => t.status === col.key);
            return (
              <div
                key={col.key}
                data-testid={`kanban-col-${col.key}`}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => {
                  if (isEditor && draggedTaskId) {
                    handleStatusChange(draggedTaskId, col.key);
                    setDraggedTaskId(null);
                  }
                }}
                className="bg-slate-100/80 border border-slate-200 rounded-xl p-3 flex flex-col gap-3 min-h-[320px]"
              >
                <div className="flex items-center justify-between px-1">
                  <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                    {col.label}
                  </h2>
                  <Badge variant={col.badgeVariant} size="xs">{colTasks.length}</Badge>
                </div>

                <div className="space-y-2.5 flex-1">
                  {colTasks.map((task) => (
                    <div
                      key={task.id}
                      draggable={isEditor}
                      onDragStart={() => setDraggedTaskId(task.id)}
                      className="bg-white rounded-lg border border-slate-200 p-3 shadow-sm space-y-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <Link
                          to={`/tasks/${task.id}`}
                          className="text-sm font-semibold text-slate-900 hover:text-blue-600 line-clamp-2"
                        >
                          {task.title}
                        </Link>
                        <Badge variant={PRIORITY_VARIANT[task.priority] || 'default'} size="xs">
                          {task.priority}
                        </Badge>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {task.is_overdue ? (
                          <Badge variant="danger" size="xs">Overdue</Badge>
                        ) : task.is_due_soon ? (
                          <Badge variant="warning" size="xs">Due soon</Badge>
                        ) : null}
                        {task.source_type && task.source_type !== 'manual' && (
                          <Badge variant="purple" size="xs">
                            From {task.source_type}
                          </Badge>
                        )}
                      </div>

                      {task.project_name && (
                        <div className="text-xs text-slate-500 truncate">
                          Project: {task.project_name}
                        </div>
                      )}

                      {task.due_date && (
                        <div className="text-[11px] text-slate-400 flex items-center gap-1">
                          <Clock className="w-3 h-3" />
                          {new Date(task.due_date).toLocaleDateString()}
                        </div>
                      )}

                      {isEditor && (
                        <select
                          aria-label={`Change status for ${task.title}`}
                          value={task.status}
                          onChange={(e) => handleStatusChange(task.id, e.target.value)}
                          className="w-full mt-1 px-2 py-1 rounded border border-slate-200 bg-slate-50 text-xs"
                        >
                          {COLUMNS.map((c) => (
                            <option key={c.key} value={c.key}>{c.label}</option>
                          ))}
                        </select>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Task</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Priority</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3">Due</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tasks.map((task) => (
                <tr key={task.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-medium text-slate-900">
                    <Link to={`/tasks/${task.id}`} className="hover:text-blue-600">
                      {task.title}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    {isEditor ? (
                      <select
                        aria-label={`Status for ${task.title}`}
                        value={task.status}
                        onChange={(e) => handleStatusChange(task.id, e.target.value)}
                        className="px-2 py-1 rounded border border-slate-200 text-xs bg-white"
                      >
                        {COLUMNS.map((c) => (
                          <option key={c.key} value={c.key}>{c.label}</option>
                        ))}
                      </select>
                    ) : (
                      <Badge size="xs">{task.status}</Badge>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant={PRIORITY_VARIANT[task.priority] || 'default'} size="xs">
                      {task.priority}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {task.source_type === 'note' && task.source_id ? (
                      <Link to={`/knowledge/${task.source_id}`} className="inline-flex items-center gap-1 text-blue-600 hover:underline">
                        Note <ExternalLink className="w-3 h-3" />
                      </Link>
                    ) : task.source_type === 'decision' && task.source_id ? (
                      <Link to={`/decisions/${task.source_id}`} className="inline-flex items-center gap-1 text-purple-600 hover:underline">
                        Decision <ExternalLink className="w-3 h-3" />
                      </Link>
                    ) : (
                      task.source_type
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {task.is_overdue ? (
                      <Badge variant="danger" size="xs">Overdue</Badge>
                    ) : task.is_due_soon ? (
                      <Badge variant="warning" size="xs">Due soon</Badge>
                    ) : task.due_date ? (
                      new Date(task.due_date).toLocaleDateString()
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create Task Modal */}
      <Modal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} title="Create Task">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Title</label>
            <input
              required
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="e.g., Verify staging migration"
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Description</label>
            <textarea
              rows={3}
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Priority</label>
              <select
                value={newPriority}
                onChange={(e) => setNewPriority(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Due Date</label>
              <input
                type="date"
                value={newDueDate}
                onChange={(e) => setNewDueDate(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Project</label>
              <select
                value={newProjectId}
                onChange={(e) => setNewProjectId(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="">None</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Assignee</label>
              <select
                value={newAssigneeId}
                onChange={(e) => setNewAssigneeId(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="">Unassigned</option>
                {members.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.user_full_name || m.user_email}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setIsCreateOpen(false)}
              className="px-4 py-2 text-sm text-slate-700 hover:bg-slate-100 rounded-lg"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isCreating}
              className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg"
            >
              {isCreating ? 'Creating...' : 'Create Task'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
