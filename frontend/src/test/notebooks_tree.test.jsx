import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PageTree } from '../components/PageTree';
import { notebooksApi } from '../api/notebooks';

vi.mock('../api/notebooks', () => ({
  notebooksApi: {
    getTree: vi.fn(),
    createNotebook: vi.fn(),
    createPage: vi.fn(),
    renamePage: vi.fn(),
    movePage: vi.fn(),
    archivePage: vi.fn(),
  },
}));

const sampleTree = {
  workspace_id: 'ws-1',
  children_limit: 200,
  children_offset: 0,
  notebooks: [
    {
      id: 'nb-1',
      name: 'Engineering',
      description: '',
      position: 0,
      is_unfiled: false,
      children_total: 1,
      has_more_children: false,
      pages: [
        {
          root_item_id: 'p1-root',
          latest_item_id: 'p1-v1',
          title: 'Architecture',
          version_number: 1,
          notebook_id: 'nb-1',
          parent_root_id: null,
          position: 0,
          children: [
            {
              root_item_id: 'p2-root',
              latest_item_id: 'p2-v1',
              title: 'Database',
              version_number: 1,
              notebook_id: 'nb-1',
              parent_root_id: 'p1-root',
              position: 0,
              children: [],
            },
          ],
        },
      ],
    },
    {
      id: null,
      name: 'Unfiled',
      description: '',
      position: 999999,
      is_unfiled: true,
      children_total: 1,
      has_more_children: false,
      pages: [
        {
          root_item_id: 'p3-root',
          latest_item_id: 'p3-v1',
          title: 'Old Note',
          version_number: 1,
          notebook_id: null,
          parent_root_id: null,
          position: 0,
          children: [],
        },
      ],
    },
  ],
};

describe('M2 PageTree Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    notebooksApi.getTree.mockResolvedValue(sampleTree);
    notebooksApi.createNotebook.mockResolvedValue({ id: 'nb-2', name: 'Product' });
    notebooksApi.renamePage.mockResolvedValue({ root_item_id: 'p1-root', title: 'Renamed Arch' });
    notebooksApi.movePage.mockResolvedValue({ root_item_id: 'p3-root', notebook_id: 'nb-1' });
    notebooksApi.archivePage.mockResolvedValue({ root_item_id: 'p3-root' });
  });

  it('renders notebooks, nested pages, Unfiled group, and supports expand/collapse, create, rename, move, and archive', async () => {
    render(
      <MemoryRouter>
        <PageTree workspaceId="ws-1" isEditor={true} />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Engineering')).toBeInTheDocument();
      expect(screen.getByText('Architecture')).toBeInTheDocument();
      expect(screen.getByText('Database')).toBeInTheDocument();
      expect(screen.getByText('Unfiled')).toBeInTheDocument();
      expect(screen.getByText('Old Note')).toBeInTheDocument();
    });

    // Collapse & expand nested children
    fireEvent.click(screen.getByLabelText('Toggle Architecture'));
    expect(screen.queryByText('Database')).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Toggle Architecture'));
    expect(screen.getByText('Database')).toBeInTheDocument();

    // Create notebook
    fireEvent.click(screen.getByLabelText('New notebook'));
    fireEvent.change(screen.getByLabelText('Notebook name'), { target: { value: 'Product' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create' }));
    await waitFor(() => {
      expect(notebooksApi.createNotebook).toHaveBeenCalledWith('ws-1', { name: 'Product' });
    });

    // Rename page
    fireEvent.click(screen.getByLabelText('Rename Architecture'));
    fireEvent.change(screen.getByLabelText('New page title'), { target: { value: 'Renamed Arch' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Name' }));
    await waitFor(() => {
      expect(notebooksApi.renamePage).toHaveBeenCalledWith('ws-1', 'p1-root', 'Renamed Arch');
    });

    // Move page via Move to... dialog
    fireEvent.click(screen.getByLabelText('Move Old Note'));
    fireEvent.change(screen.getByLabelText('Destination notebook'), { target: { value: 'nb-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Move Page' }));
    await waitFor(() => {
      expect(notebooksApi.movePage).toHaveBeenCalledWith('ws-1', 'p3-root', {
        notebook_id: 'nb-1',
        parent_root_id: null,
        position: 0,
      });
    });

    // Archive page
    fireEvent.click(screen.getByLabelText('Archive Old Note'));
    await waitFor(() => {
      expect(notebooksApi.archivePage).toHaveBeenCalledWith('ws-1', 'p3-root');
    });
  });
});
