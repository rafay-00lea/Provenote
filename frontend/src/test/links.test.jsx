import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { LinksPanel } from '../components/LinksPanel';
import { graphApi } from '../api/graph';

vi.mock('../api/graph', () => ({
  graphApi: {
    listLinks: vi.fn(),
    createLink: vi.fn(),
    deleteLink: vi.fn(),
    getNoteBacklinks: vi.fn(),
    getImpact: vi.fn(),
  },
}));

describe('M5 LinksPanel Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('lists outgoing links, backlinks, restricted placeholders, creates/deletes links, and shows impact', async () => {
    graphApi.listLinks.mockResolvedValue([
      {
        id: 'lnk-1',
        workspace_id: 'ws-1',
        from_type: 'note',
        from_id: 'note-1',
        from_title: 'Cache Strategy',
        from_restricted: false,
        to_type: 'decision',
        to_id: 'dec-1',
        to_title: 'Adopt Redis',
        to_restricted: false,
        type: 'supports',
        origin: 'explicit',
        readonly: false,
      },
    ]);
    graphApi.getNoteBacklinks.mockResolvedValue([
      {
        id: 'lnk-2',
        workspace_id: 'ws-1',
        from_type: 'note',
        from_id: null,
        from_title: 'Restricted record',
        from_restricted: true,
        to_type: 'note',
        to_id: 'note-1',
        to_title: 'Cache Strategy',
        to_restricted: false,
        type: 'relates-to',
        origin: 'wiki_link',
        readonly: false,
      },
    ]);
    graphApi.createLink.mockResolvedValue({ id: 'lnk-3' });
    graphApi.deleteLink.mockResolvedValue(undefined);
    graphApi.getImpact.mockResolvedValue({
      subject_type: 'note',
      subject_id: 'note-1',
      subject_title: 'Cache Strategy',
      total_affected: 1,
      affected: [
        {
          entity_type: 'decision',
          entity_id: 'dec-1',
          title: 'Adopt Redis',
          restricted: false,
          relationship_type: 'supports',
          direction: 'outgoing',
          origin: 'explicit',
          relationship_path: 'Cache Strategy --[supports]--> Adopt Redis',
        },
      ],
    });

    render(
      <MemoryRouter>
        <LinksPanel
          workspaceId="ws-1"
          entityType="note"
          entityId="note-1"
          rootId="note-1"
          isEditor={true}
          availableTargets={[
            { type: 'decision', id: 'dec-1', title: 'Adopt Redis' },
            { type: 'decision', id: 'dec-2', title: 'TTL Policy' },
          ]}
        />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('link', { name: /\[decision\] Adopt Redis/i })).toBeInTheDocument();
      expect(screen.getByText('Restricted record')).toBeInTheDocument();
    });

    // Add a new typed link
    fireEvent.change(screen.getByLabelText('Relationship type'), {
      target: { value: 'depends-on' },
    });
    fireEvent.change(screen.getByLabelText('Target record'), {
      target: { value: 'decision:dec-2' },
    });
    fireEvent.click(screen.getByRole('button', { name: /add link/i }));

    await waitFor(() => {
      expect(graphApi.createLink).toHaveBeenCalledWith('ws-1', {
        from_type: 'note',
        from_id: 'note-1',
        to_type: 'decision',
        to_id: 'dec-2',
        type: 'depends-on',
      });
    });

    // Delete link
    fireEvent.click(screen.getByTitle('Remove link'));
    await waitFor(() => {
      expect(graphApi.deleteLink).toHaveBeenCalledWith('ws-1', 'lnk-1');
    });

    // Open Impact modal
    fireEvent.click(screen.getByRole('button', { name: /impact/i }));
    await waitFor(() => {
      expect(screen.getByText('Cache Strategy --[supports]--> Adopt Redis')).toBeInTheDocument();
    });
  });
});
