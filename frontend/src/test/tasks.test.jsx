import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { TasksPage } from '../pages/TasksPage';
import { ProjectDetailPage } from '../pages/ProjectDetailPage';
import { TaskSuggestionPanel } from '../components/TaskSuggestionPanel';
import { authApi } from '../api/auth';
import { workspaceApi } from '../api/workspaces';
import { tasksApi } from '../api/tasks';
import { knowledgeApi } from '../api/knowledge';
import { decisionsApi } from '../api/decisions';

vi.mock('../api/auth', () => ({
  authApi: {
    getMe: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
  },
}));

vi.mock('../api/workspaces', () => ({
  workspaceApi: {
    list: vi.fn(),
    get: vi.fn(),
  },
}));

vi.mock('../api/tasks', () => ({
  tasksApi: {
    listTasks: vi.fn(),
    listProjects: vi.fn(),
    getProject: vi.fn(),
    getReminders: vi.fn(),
    updateTaskStatus: vi.fn(),
    createTask: vi.fn(),
    acceptSuggestion: vi.fn(),
    rejectSuggestion: vi.fn(),
    linkProjectEntity: vi.fn(),
  },
}));

vi.mock('../api/knowledge', () => ({
  knowledgeApi: {
    list: vi.fn(),
  },
}));

vi.mock('../api/decisions', () => ({
  decisionsApi: {
    list: vi.fn(),
  },
}));

const mockOwner = {
  id: 'user-1',
  email: 'alice@example.com',
  full_name: 'Alice Researcher',
};

const mockWorkspace = {
  id: 'ws-1',
  name: 'Core Engineering',
  type: 'team',
  owner_id: 'user-1',
  current_user_role: 'owner',
  members: [
    { user_id: 'user-1', user_full_name: 'Alice Researcher', user_email: 'alice@example.com', role: 'owner' },
  ],
};

function renderWithProviders(ui, initialEntries = ['/']) {
  localStorage.setItem('token', 'valid-token');
  authApi.getMe.mockResolvedValue(mockOwner);
  workspaceApi.list.mockResolvedValue([mockWorkspace]);
  workspaceApi.get.mockResolvedValue(mockWorkspace);

  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <WorkspaceProvider>{ui}</WorkspaceProvider>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe('M11 Tasks, Kanban Board, Projects & Suggestion Panel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders Kanban columns, due-soon badge, list toggle, and triggers status change', async () => {
    const sampleTasks = [
      {
        id: 'task-1',
        workspace_id: 'ws-1',
        title: 'Audit backup script',
        status: 'todo',
        priority: 'high',
        source_type: 'note',
        source_id: 'note-1',
        is_due_soon: true,
        is_overdue: false,
        due_date: '2026-12-05T00:00:00Z',
      },
      {
        id: 'task-2',
        workspace_id: 'ws-1',
        title: 'Document schema',
        status: 'done',
        priority: 'medium',
        source_type: 'manual',
        is_due_soon: false,
        is_overdue: false,
      },
    ];
    tasksApi.listTasks.mockResolvedValue(sampleTasks);
    tasksApi.listProjects.mockResolvedValue([]);
    tasksApi.getReminders.mockResolvedValue([sampleTasks[0]]);
    tasksApi.updateTaskStatus.mockResolvedValue({ ...sampleTasks[0], status: 'in_progress' });

    renderWithProviders(<TasksPage />);

    await waitFor(() => {
      expect(screen.getAllByText('Audit backup script').length).toBeGreaterThanOrEqual(1);
    });

    expect(screen.getByTestId('kanban-col-todo')).toBeInTheDocument();
    expect(screen.getByTestId('kanban-col-in_progress')).toBeInTheDocument();
    expect(screen.getByTestId('kanban-col-blocked')).toBeInTheDocument();
    expect(screen.getByTestId('kanban-col-done')).toBeInTheDocument();
    expect(screen.getAllByText(/Due soon/i).length).toBeGreaterThanOrEqual(1);

    // Status change via dropdown triggers API
    const select = screen.getByLabelText('Change status for Audit backup script');
    fireEvent.change(select, { target: { value: 'in_progress' } });

    await waitFor(() => {
      expect(tasksApi.updateTaskStatus).toHaveBeenCalledWith('ws-1', 'task-1', 'in_progress');
    });

    // Switch to List view
    fireEvent.click(screen.getByText('List'));
    expect(screen.getByText('Document schema')).toBeInTheDocument();
  });

  it('renders TaskSuggestionPanel with labelled suggestion and accept/reject callbacks', () => {
    const onAccept = vi.fn();
    const onReject = vi.fn();
    const suggestions = [
      {
        id: 'sug-1',
        text: 'Rotate staging credentials',
        method: 'rule',
        source_version: 2,
        suggestion_label: 'suggestion',
      },
    ];

    const { rerender } = render(
      <TaskSuggestionPanel
        suggestions={suggestions}
        isEditor={true}
        onAccept={onAccept}
        onReject={onReject}
      />
    );

    expect(screen.getByText('Rotate staging credentials')).toBeInTheDocument();
    expect(screen.getByText(/Suggestion — requires confirmation/i)).toBeInTheDocument();

    fireEvent.click(screen.getByText('Accept'));
    expect(onAccept).toHaveBeenCalledWith('sug-1');

    fireEvent.click(screen.getByText('Reject'));
    expect(onReject).toHaveBeenCalledWith('sug-1');

    // Viewers do not see Accept/Reject buttons
    rerender(
      <TaskSuggestionPanel
        suggestions={suggestions}
        isEditor={false}
        onAccept={onAccept}
        onReject={onReject}
      />
    );
    expect(screen.queryByText('Accept')).not.toBeInTheDocument();
    expect(screen.queryByText('Reject')).not.toBeInTheDocument();
  });

  it('renders ProjectDetailPage with progress bar, linked items, and breakdown suggestions', async () => {
    tasksApi.getProject.mockResolvedValue({
      id: 'proj-1',
      workspace_id: 'ws-1',
      name: 'Knowledge Graph Rollout',
      goal: 'Connect notes and decisions',
      status: 'active',
      total_tasks: 2,
      done_tasks: 1,
      progress_percent: 50,
      open_review_count: 1,
      tasks: [
        { id: 't1', title: 'Define schema', status: 'done' },
        { id: 't2', title: 'Build UI', status: 'todo' },
      ],
      linked_items: [
        { id: 'lk-1', entity_type: 'note', entity_id: 'n-1', title: 'Spec Note', open_review_count: 1 },
      ],
      suggested_tasks: [
        { id: 's-1', text: 'Write benchmarks', method: 'rule', source_version: 1, suggestion_label: 'suggestion' },
      ],
    });
    knowledgeApi.list.mockResolvedValue([]);
    decisionsApi.list.mockResolvedValue([]);

    renderWithProviders(
      <Routes>
        <Route path="/projects/:id" element={<ProjectDetailPage />} />
      </Routes>,
      ['/projects/proj-1']
    );

    await waitFor(() => {
      expect(screen.getByText('Knowledge Graph Rollout')).toBeInTheDocument();
    });

    expect(screen.getByText(/Progress: 1\/2 tasks \(50%\)/i)).toBeInTheDocument();
    expect(screen.getByText(/1 Open Reviews/i)).toBeInTheDocument();
    expect(screen.getByText('Spec Note')).toBeInTheDocument();
    expect(screen.getByText('Write benchmarks')).toBeInTheDocument();
  });
});
