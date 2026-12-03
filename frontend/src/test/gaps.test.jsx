import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { KnowledgeGapsPage } from '../pages/KnowledgeGapsPage';
import { authApi } from '../api/auth';
import { workspaceApi } from '../api/workspaces';
import { gapsApi } from '../api/gaps';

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

vi.mock('../api/gaps', () => ({
  gapsApi: {
    scan: vi.fn(),
    list: vi.fn(),
    review: vi.fn(),
    getDecisionCompleteness: vi.fn(),
  },
}));

const sampleGaps = [
  {
    id: 'gap-1',
    workspace_id: 'ws-1',
    kind: 'incomplete_decision',
    subject_type: 'decision',
    subject_id: 'dec-1',
    subject_readable: true,
    title: 'Incomplete decision: Adopt Event Bus',
    explanation: "Decision 'Adopt Event Bus' has completeness gaps: missing evidence.",
    suggested_action: 'Add missing evidence.',
    evidence: [{ entity_type: 'decision', entity_id: 'dec-1', title: 'Adopt Event Bus', readable: true }],
    status: 'open',
  },
  {
    id: 'gap-2',
    workspace_id: 'ws-1',
    kind: 'broken_link',
    subject_type: 'note',
    subject_id: 'note-1',
    subject_readable: true,
    title: 'Broken link: [[Dead Letter Policy]]',
    explanation: 'Note references unresolved [[Dead Letter Policy]].',
    suggested_action: 'Create defining note.',
    evidence: [{ entity_type: 'note', entity_id: 'note-1', title: 'Messaging Overview', readable: true }],
    status: 'open',
  },
];

describe('M9 Knowledge Gaps Page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('groups gaps by kind, shows evidence links, requires rationale, and triggers Create task & Scan', async () => {
    localStorage.setItem('token', 'valid-token');
    authApi.getMe.mockResolvedValue({ id: 'u1', email: 'a@b.com', full_name: 'Alice' });
    const ws = { id: 'ws-1', name: 'Lab', type: 'team', owner_id: 'u1', current_user_role: 'owner' };
    workspaceApi.list.mockResolvedValue([ws]);
    workspaceApi.get.mockResolvedValue(ws);

    gapsApi.list.mockResolvedValue(sampleGaps);
    gapsApi.scan.mockResolvedValue({
      new_gaps: 0,
      auto_closed_questions: 0,
      total_open: 2,
      gaps: sampleGaps,
    });
    gapsApi.review.mockResolvedValue({ ...sampleGaps[0], status: 'accepted' });

    render(
      <MemoryRouter>
        <AuthProvider>
          <WorkspaceProvider>
            <KnowledgeGapsPage />
          </WorkspaceProvider>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Incomplete decision: Adopt Event Bus')).toBeInTheDocument();
    });

    expect(screen.getByRole('heading', { name: 'Incomplete Decisions' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Broken / Unresolved Links' })).toBeInTheDocument();
    expect(screen.getByText('Messaging Overview')).toBeInTheDocument();

    // Rationale validation before creating task
    const createButtons = screen.getAllByText('Create task');
    fireEvent.click(createButtons[0]);
    expect(screen.getByText(/Rationale is required/i)).toBeInTheDocument();
    expect(gapsApi.review).not.toHaveBeenCalled();

    // Enter rationale and click Create task
    fireEvent.change(screen.getByLabelText('Rationale for Incomplete decision: Adopt Event Bus'), {
      target: { value: 'Follow up with benchmarks' },
    });
    fireEvent.click(createButtons[0]);

    await waitFor(() => {
      expect(gapsApi.review).toHaveBeenCalledWith('ws-1', 'gap-1', {
        action: 'accept',
        create: 'task',
        rationale: 'Follow up with benchmarks',
      });
    });

    // Scan button triggers scan API
    fireEvent.click(screen.getByText('Scan Knowledge Gaps'));
    await waitFor(() => {
      expect(gapsApi.scan).toHaveBeenCalledWith('ws-1');
    });
  });

  it('hides review & scan actions for Viewer role', async () => {
    localStorage.setItem('token', 'valid-token');
    authApi.getMe.mockResolvedValue({ id: 'u2', email: 'v@b.com', full_name: 'Viewer' });
    const ws = { id: 'ws-1', name: 'Lab', type: 'team', owner_id: 'u1', current_user_role: 'viewer' };
    workspaceApi.list.mockResolvedValue([ws]);
    workspaceApi.get.mockResolvedValue(ws);
    gapsApi.list.mockResolvedValue(sampleGaps);

    render(
      <MemoryRouter>
        <AuthProvider>
          <WorkspaceProvider>
            <KnowledgeGapsPage />
          </WorkspaceProvider>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Incomplete decision: Adopt Event Bus')).toBeInTheDocument();
    });
    expect(screen.queryByText('Scan Knowledge Gaps')).not.toBeInTheDocument();
    expect(screen.queryByText('Create task')).not.toBeInTheDocument();
  });
});
