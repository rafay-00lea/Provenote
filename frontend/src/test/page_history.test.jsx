import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PageHistoryPanel } from '../components/PageHistoryPanel';
import { knowledgeApi } from '../api/knowledge';
import { notebooksApi } from '../api/notebooks';

vi.mock('../api/knowledge', () => ({
  knowledgeApi: {
    get: vi.fn(),
  },
}));

vi.mock('../api/notebooks', () => ({
  notebooksApi: {
    restorePageVersion: vi.fn(),
  },
}));

describe('M2 P5 PageHistoryPanel Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  const item = {
    id: 'v2-id',
    root_item_id: 'root-1',
    version_number: 2,
    title: 'Architecture Note',
    content: 'Current v2',
    created_at: '2026-12-02T10:00:00Z',
  };

  const history = [
    {
      id: 'v1-id',
      root_item_id: 'root-1',
      version_number: 1,
      title: 'Architecture Note',
      content: 'Old v1',
      created_at: '2026-12-01T10:00:00Z',
      changed_by_name: 'Alice Researcher',
      change_summary: 'Initial draft',
    },
    {
      ...item,
      changed_by_name: 'Bob Editor',
      change_summary: 'Added caching notes',
    },
  ];

  it('renders ordered versions with actor/summary, supports compare and confirmed restore', async () => {
    const onCompare = vi.fn();
    const onRestored = vi.fn();
    notebooksApi.restorePageVersion.mockResolvedValue({
      id: 'v3-id',
      version_number: 3,
    });

    render(
      <MemoryRouter>
        <PageHistoryPanel
          workspaceId="ws-1"
          item={item}
          history={history}
          isEditor={true}
          onCompareWithCurrent={onCompare}
          onVersionRestored={onRestored}
        />
      </MemoryRouter>
    );

    expect(screen.getByText('Version 2')).toBeInTheDocument();
    expect(screen.getByText('Version 1')).toBeInTheDocument();
    expect(screen.getByText(/Alice Researcher/)).toBeInTheDocument();
    expect(screen.getByText('Initial draft')).toBeInTheDocument();
    expect(screen.getByText('Added caching notes')).toBeInTheDocument();

    // Compare with current
    fireEvent.click(screen.getByRole('button', { name: /Compare with current/i }));
    expect(onCompare).toHaveBeenCalledWith('v1-id', 'v2-id');

    // Restore with confirmation
    fireEvent.click(screen.getByRole('button', { name: /Restore this version/i }));
    expect(screen.getByText(/Create a new version from v1\?/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Confirm restore/i }));

    await waitFor(() => {
      expect(notebooksApi.restorePageVersion).toHaveBeenCalledWith('ws-1', 'root-1', {
        version_number: 1,
        base_version_number: 2,
      });
    });
    expect(onRestored).toHaveBeenCalledWith({ id: 'v3-id', version_number: 3 });
  });

  it('shows clear message when View as of finds no version before timestamp and hides restore for viewer', async () => {
    knowledgeApi.get.mockRejectedValueOnce({ response: { status: 404 } });

    render(
      <MemoryRouter>
        <PageHistoryPanel
          workspaceId="ws-1"
          item={item}
          history={history}
          isEditor={false}
        />
      </MemoryRouter>
    );

    expect(screen.queryByRole('button', { name: /Restore this version/i })).not.toBeInTheDocument();
    expect(screen.getByText(/Time basis:/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('View as of timestamp'), {
      target: { value: '2025-01-01T00:00' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^View as of$/i }));

    await screen.findByText('No version recorded before this time');
  });
});
