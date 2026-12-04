import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PageTree } from '../components/PageTree';
import { AttachmentsPanel } from '../components/AttachmentsPanel';
import { notebooksApi } from '../api/notebooks';

vi.mock('../api/notebooks', () => ({
  notebooksApi: {
    getTree: vi.fn(),
    listTemplates: vi.fn(),
    createPage: vi.fn(),
    createNotebook: vi.fn(),
    renamePage: vi.fn(),
    movePage: vi.fn(),
    archivePage: vi.fn(),
    listAttachments: vi.fn(),
    uploadAttachment: vi.fn(),
    downloadAttachment: vi.fn(),
    deleteAttachment: vi.fn(),
  },
}));

describe('M2 P4 Template Picker & Attachments Panel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('PageTree template picker passes template_key on create and tag filter queries getTree', async () => {
    notebooksApi.getTree.mockResolvedValue({
      workspace_id: 'ws-1',
      notebooks: [
        {
          id: 'nb-1',
          name: 'Product',
          is_unfiled: false,
          pages: [
            {
              root_item_id: 'root-1',
              latest_item_id: 'item-1',
              title: 'Existing Note',
              version_number: 1,
              notebook_id: 'nb-1',
              children: [],
            },
          ],
        },
      ],
    });
    notebooksApi.listTemplates.mockResolvedValue([
      { key: 'meeting', name: 'Meeting Notes', description: 'Agenda', content_json: { type: 'doc', content: [] } },
      { key: 'decision', name: 'Decision Record', description: 'Context', content_json: { type: 'doc', content: [] } },
    ]);
    notebooksApi.createPage.mockResolvedValue({
      root_item_id: 'root-2',
      latest_item_id: 'item-2',
      title: 'Team Sync',
    });

    render(
      <MemoryRouter>
        <PageTree workspaceId="ws-1" isEditor={true} />
      </MemoryRouter>
    );

    await screen.findByText('Existing Note');

    // Tag filter triggers getTree with { tag }
    fireEvent.change(screen.getByLabelText('Filter pages by tag'), { target: { value: 'arch' } });
    await waitFor(() => {
      expect(notebooksApi.getTree).toHaveBeenCalledWith('ws-1', { tag: 'arch' });
    });

    // Open New page modal and pick Meeting Notes template
    fireEvent.click(screen.getByRole('button', { name: 'New page' }));
    fireEvent.change(screen.getByLabelText('Page title'), { target: { value: 'Team Sync' } });
    fireEvent.change(screen.getByLabelText('Page template'), { target: { value: 'meeting' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Page' }));

    await waitFor(() => {
      expect(notebooksApi.createPage).toHaveBeenCalledWith(
        'ws-1',
        expect.objectContaining({
          title: 'Team Sync',
          template_key: 'meeting',
        })
      );
    });
  });

  it('AttachmentsPanel lists, uploads, deletes for editor and hides write controls for viewer', async () => {
    notebooksApi.listAttachments.mockResolvedValue([
      {
        id: 'att-1',
        filename: 'spec.pdf',
        mime: 'application/pdf',
        size: 2048,
      },
    ]);
    notebooksApi.uploadAttachment.mockResolvedValue({
      id: 'att-2',
      filename: 'notes.txt',
      mime: 'text/plain',
      size: 120,
    });
    notebooksApi.deleteAttachment.mockResolvedValue(undefined);

    const { rerender } = render(
      <AttachmentsPanel workspaceId="ws-1" rootId="root-1" isEditor={true} />
    );

    await screen.findByText('spec.pdf');
    expect(screen.getByText(/2\.0 KB/)).toBeInTheDocument();

    // Upload file
    const file = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    fireEvent.change(screen.getByLabelText('Upload attachment'), {
      target: { files: [file] },
    });
    await waitFor(() => {
      expect(notebooksApi.uploadAttachment).toHaveBeenCalledWith('ws-1', 'root-1', file);
    });

    // Delete file
    fireEvent.click(screen.getByRole('button', { name: 'Delete spec.pdf' }));
    await waitFor(() => {
      expect(notebooksApi.deleteAttachment).toHaveBeenCalledWith('ws-1', 'root-1', 'att-1');
    });

    // Viewer mode hides upload and delete
    rerender(<AttachmentsPanel workspaceId="ws-1" rootId="root-1" isEditor={false} />);
    expect(screen.queryByLabelText('Upload attachment')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete spec.pdf' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Download spec.pdf' })).toBeInTheDocument();
  });
});
