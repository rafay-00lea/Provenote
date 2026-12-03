import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { SearchPage } from '../pages/SearchPage';
import { authApi } from '../api/auth';
import { workspaceApi } from '../api/workspaces';
import { searchApi } from '../api/search';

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

vi.mock('../api/search', () => ({
  searchApi: {
    search: vi.fn(),
  },
}));

describe('M6 SearchPage Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders search results with type badges, version numbers, highlighted snippets, and filter chips', async () => {
    localStorage.setItem('token', 'valid-token');
    authApi.getMe.mockResolvedValue({ id: 'u1', email: 'a@b.com', full_name: 'Alice' });
    const ws = { id: 'ws-1', name: 'Engineering', type: 'team', owner_id: 'u1', current_user_role: 'viewer' };
    workspaceApi.list.mockResolvedValue([ws]);
    workspaceApi.get.mockResolvedValue(ws);

    searchApi.search.mockResolvedValue({
      query: 'Redis',
      workspace_id: 'ws-1',
      total: 2,
      page: 1,
      limit: 20,
      time_basis: 'latest_active',
      items: [
        {
          id: 'note-1',
          type: 'note',
          title: 'Cache Guide',
          snippet: 'Use <mark>Redis</mark> for low latency.',
          version_number: 2,
          status: 'active',
          tags: ['cache'],
          author_name: 'Alice',
          last_modified: '2026-12-01T10:00:00Z',
          recorded_at: '2026-12-01T10:00:00Z',
        },
        {
          id: 'dec-1',
          type: 'decision',
          title: 'Adopt Redis',
          snippet: 'Outcome: <mark>Redis</mark> Cluster.',
          version_number: 1,
          status: 'active',
          tags: [],
          author_name: 'Alice',
          last_modified: '2026-12-02T10:00:00Z',
          recorded_at: '2026-12-02T10:00:00Z',
        },
      ],
    });

    render(
      <MemoryRouter initialEntries={['/search?q=Redis']}>
        <AuthProvider>
          <WorkspaceProvider>
            <SearchPage />
          </WorkspaceProvider>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Cache Guide')).toBeInTheDocument();
      expect(screen.getByText('Adopt Redis')).toBeInTheDocument();
      expect(screen.getByText('v2')).toBeInTheDocument();
      expect(screen.getAllByText('Redis', { selector: 'mark' })).toHaveLength(2);
    });

    // Click "Decisions" filter chip
    fireEvent.click(screen.getByRole('button', { name: 'Decisions' }));
    await waitFor(() => {
      expect(searchApi.search).toHaveBeenLastCalledWith(
        'ws-1',
        expect.objectContaining({ q: 'Redis', type: 'decision', page: 1, limit: 20 })
      );
    });
  });
});
