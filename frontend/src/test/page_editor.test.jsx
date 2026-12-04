import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { PageEditor } from '../components/PageEditor';
import { notebooksApi } from '../api/notebooks';
import { knowledgeApi } from '../api/knowledge';
import { plainTextToTipTapDoc } from '../utils/tiptapContent';

vi.mock('../api/notebooks', () => ({
  notebooksApi: {
    putDraft: vi.fn(),
    savePageVersion: vi.fn(),
  },
}));

vi.mock('../api/knowledge', () => ({
  knowledgeApi: {
    getLatest: vi.fn(),
  },
}));

describe('M2 P3 PageEditor Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('renders structured blocks with dir="auto", Urdu text, and converts legacy plain content', () => {
    const legacyDoc = plainTextToTipTapDoc(
      '# Architecture\n- [ ] Check backup\n- Bullet item\n1. First step\n> Important quote\n```\nconst x = 1;\n```\nفیصلہ'
    );
    expect(legacyDoc.content.some((b) => b.type === 'taskList')).toBe(true);
    expect(legacyDoc.content.some((b) => b.type === 'heading' && b.attrs.level === 1)).toBe(true);

    const item = {
      id: 'item-1',
      root_item_id: 'root-1',
      version_number: 2,
      created_at: '2026-12-01T10:00:00Z',
      content_json: {
        type: 'doc',
        content: [
          { type: 'heading', attrs: { level: 1 }, content: [{ type: 'text', text: 'Main Heading' }] },
          { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Sub Heading' }] },
          {
            type: 'taskList',
            content: [
              {
                type: 'taskItem',
                attrs: { checked: false },
                content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Todo item' }] }],
              },
            ],
          },
          { type: 'blockquote', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Quoted text' }] }] },
          { type: 'codeBlock', content: [{ type: 'text', text: 'echo hello' }] },
          {
            type: 'paragraph',
            content: [
              {
                type: 'text',
                text: 'Docs link',
                marks: [{ type: 'link', attrs: { href: 'https://example.com' } }],
              },
            ],
          },
          { type: 'paragraph', content: [{ type: 'text', text: 'یہ اردو متن ہے' }] },
        ],
      },
    };

    const { container } = render(
      <PageEditor workspaceId="ws-1" item={item} isEditor={true} />
    );

    expect(screen.getByText('Main Heading').closest('h1')).toHaveAttribute('dir', 'auto');
    expect(screen.getByText('Sub Heading').closest('h2')).toBeInTheDocument();
    expect(screen.getByText('Todo item')).toBeInTheDocument();
    expect(screen.getByText('Quoted text').closest('blockquote')).toHaveAttribute('dir', 'auto');
    expect(screen.getByText('echo hello')).toBeInTheDocument();
    expect(screen.getByText('Docs link').closest('a')).toHaveAttribute('href', 'https://example.com');
    expect(screen.getByText('یہ اردو متن ہے').closest('p')).toHaveAttribute('dir', 'auto');
    expect(container.querySelector('[data-testid="page-editor-content"]')).toHaveAttribute('dir', 'auto');
  });

  it('debounces autosave PUT draft so multiple rapid edits trigger API once after 1.5s', async () => {
    vi.useFakeTimers();
    notebooksApi.putDraft.mockResolvedValue({ id: 'draft-1' });

    const item = {
      id: 'item-1',
      root_item_id: 'root-1',
      version_number: 1,
      created_at: '2026-12-01T10:00:00Z',
      content: 'Initial line',
    };

    render(<PageEditor workspaceId="ws-1" item={item} isEditor={true} />);
    const editorEl = screen.getByTestId('page-editor-content');

    // Simulate editing via TipTap ProseMirror input
    await act(async () => {
      editorEl.textContent = 'First edit';
      fireEvent.input(editorEl);
      await vi.advanceTimersByTimeAsync(500);
      editorEl.textContent = 'Second edit';
      fireEvent.input(editorEl);
      await vi.advanceTimersByTimeAsync(1000);
    });

    // Not yet 1500ms since second edit
    expect(notebooksApi.putDraft).not.toHaveBeenCalled();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(600);
    });

    expect(notebooksApi.putDraft).toHaveBeenCalledTimes(1);
    expect(notebooksApi.putDraft).toHaveBeenCalledWith(
      'ws-1',
      'root-1',
      expect.objectContaining({ base_version_number: 1 })
    );
    expect(screen.getByTestId('editor-save-status')).toHaveTextContent('Draft saved');
  });

  it('keeps edited text in memory on autosave error and retries cleanly', async () => {
    vi.useFakeTimers();
    notebooksApi.putDraft
      .mockRejectedValueOnce(new Error('Network down'))
      .mockResolvedValueOnce({ id: 'draft-1' });

    const item = {
      id: 'item-1',
      root_item_id: 'root-1',
      version_number: 1,
      created_at: '2026-12-01T10:00:00Z',
      content: 'Keep me',
    };

    render(<PageEditor workspaceId="ws-1" item={item} isEditor={true} />);
    const editorEl = screen.getByTestId('page-editor-content');

    await act(async () => {
      editorEl.textContent = 'Unsaved user work';
      fireEvent.input(editorEl);
      await vi.advanceTimersByTimeAsync(1600);
    });

    expect(screen.getByTestId('editor-save-status')).toHaveTextContent('Error — retry');
    // Text is preserved in the editor
    expect(editorEl.textContent).toContain('Unsaved user work');

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    });

    expect(notebooksApi.putDraft).toHaveBeenCalledTimes(2);
    expect(screen.getByTestId('editor-save-status')).toHaveTextContent('Draft saved');
  });

  it('shows 409 conflict banner and supports Reload latest & Save mine as new version', async () => {
    const conflictErr = {
      response: {
        status: 409,
        data: { detail: { latest_version_number: 4, latest_version_id: 'item-4' } },
      },
    };
    notebooksApi.savePageVersion
      .mockRejectedValueOnce(conflictErr)
      .mockResolvedValueOnce({ id: 'item-5', version_number: 5 });
    knowledgeApi.getLatest.mockResolvedValue({
      id: 'item-4',
      root_item_id: 'root-1',
      version_number: 4,
      created_at: '2026-12-02T10:00:00Z',
      content: 'Server latest text',
    });

    const onVersionSaved = vi.fn();
    const item = {
      id: 'item-1',
      root_item_id: 'root-1',
      version_number: 1,
      created_at: '2026-12-01T10:00:00Z',
      content: 'Local text',
    };

    render(
      <PageEditor
        workspaceId="ws-1"
        item={item}
        isEditor={true}
        onVersionSaved={onVersionSaved}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: /Save Version/i }));

    const banner = await screen.findByTestId('editor-conflict-banner');
    expect(banner).toHaveTextContent('v4');
    expect(screen.getByRole('button', { name: /Reload latest/i })).toBeInTheDocument();

    // Save mine as new version re-bases on latest_version_number (4)
    fireEvent.click(screen.getByRole('button', { name: /Save mine as new version/i }));

    await waitFor(() => {
      expect(notebooksApi.savePageVersion).toHaveBeenCalledTimes(2);
    });
    expect(notebooksApi.savePageVersion).toHaveBeenLastCalledWith(
      'ws-1',
      'root-1',
      expect.objectContaining({ base_version_number: 4 })
    );
    expect(onVersionSaved).toHaveBeenCalledWith({ id: 'item-5', version_number: 5 });
  });

  it('renders read-only for viewers without toolbar or autosave', () => {
    const item = {
      id: 'item-1',
      root_item_id: 'root-1',
      version_number: 1,
      created_at: '2026-12-01T10:00:00Z',
      content: 'Viewer read-only note',
    };

    render(<PageEditor workspaceId="ws-1" item={item} isEditor={false} />);

    expect(screen.getByText('Viewer read-only note')).toBeInTheDocument();
    expect(screen.queryByRole('toolbar')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Save Version/i })).not.toBeInTheDocument();
    expect(screen.getByTestId('page-editor-content')).toHaveAttribute('contenteditable', 'false');
    expect(notebooksApi.putDraft).not.toHaveBeenCalled();
  });
});
