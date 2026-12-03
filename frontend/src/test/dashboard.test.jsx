import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { DashboardPage } from '../pages/DashboardPage';
import { authApi } from '../api/auth';
import { workspaceApi } from '../api/workspaces';
import { dashboardApi } from '../api/dashboard';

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

vi.mock('../api/dashboard', () => ({
  dashboardApi: {
    get: vi.fn(),
  },
}));

describe('M13 DashboardPage Cards & Activity Feed', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders summary cards linking to target pages, recent notes, and activity feed', async () => {
    localStorage.setItem('token', 'valid-token');
    authApi.getMe.mockResolvedValue({ id: 'u1', email: 'a@b.com', full_name: 'Alice' });
    const ws = { id: 'ws-1', name: 'Engineering', type: 'team', owner_id: 'u1', current_user_role: 'viewer' };
    workspaceApi.list.mockResolvedValue([ws]);
    workspaceApi.get.mockResolvedValue(ws);

    dashboardApi.get.mockResolvedValue({
      workspace_id: 'ws-1',
      counts: {
        notes: 4,
        decisions: 2,
        open_tasks: 3,
        pending_reviews: 1,
        open_contradictions: 2,
        open_gaps: 5,
      },
      recent_notes: [
        {
          id: 'note-1',
          root_item_id: 'note-1',
          title: 'Architecture Overview',
          version_number: 2,
          updated_at: '2026-12-03T10:00:00Z',
        },
      ],
      activity_feed: [
        {
          id: 'act-1',
          at: '2026-12-03T11:00:00Z',
          action: 'knowledge_updated',
          target_type: 'knowledge',
          target_id: 'note-1',
          actor_id: 'u1',
          actor_name: 'Alice',
          summary: 'knowledge: knowledge updated',
        },
      ],
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <WorkspaceProvider>
            <DashboardPage />
          </WorkspaceProvider>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Recent Notes', { selector: 'div' })).toBeInTheDocument();
      expect(screen.getByText('Open Tasks')).toBeInTheDocument();
      expect(screen.getByText('Pending Reviews')).toBeInTheDocument();
      expect(screen.getByText('Open Contradictions')).toBeInTheDocument();
      expect(screen.getByText('Open Gaps')).toBeInTheDocument();
      expect(screen.getByText('Architecture Overview')).toBeInTheDocument();
      expect(screen.getByText('knowledge: knowledge updated')).toBeInTheDocument();
    });

    const cardsContainer = screen.getByTestId('dashboard-cards');
    const links = Array.from(cardsContainer.querySelectorAll('a')).map((a) => a.getAttribute('href'));
    expect(links).toEqual([
      '/knowledge',
      '/decisions',
      '/tasks',
      '/reviews',
      '/contradictions',
      '/gaps',
    ]);
  });
});
