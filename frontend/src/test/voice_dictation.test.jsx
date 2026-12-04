import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { PageEditor } from '../components/PageEditor';
import { VOICE_NOTICE_STORAGE_KEY } from '../components/VoiceDictationControls';

vi.mock('../api/notebooks', () => ({
  notebooksApi: {
    putDraft: vi.fn().mockResolvedValue({ id: 'draft-1' }),
    savePageVersion: vi.fn(),
  },
}));

vi.mock('../api/knowledge', () => ({
  knowledgeApi: {
    getLatest: vi.fn(),
  },
}));

describe('M2 P7 Voice Dictation', () => {
  const originalSR = window.SpeechRecognition;
  const originalWebkitSR = window.webkitSpeechRecognition;

  let lastInstance = null;

  function installMockSpeechRecognition() {
    lastInstance = null;
    class MockSpeechRecognition {
      constructor() {
        this.lang = 'en-US';
        this.continuous = false;
        this.interimResults = false;
        this.onresult = null;
        this.onerror = null;
        this.onend = null;
        this.start = vi.fn();
        this.stop = vi.fn();
        this.abort = vi.fn();
        lastInstance = this;
      }
    }
    window.SpeechRecognition = MockSpeechRecognition;
    window.webkitSpeechRecognition = undefined;
  }

  const baseItem = {
    id: 'item-1',
    root_item_id: 'root-1',
    version_number: 1,
    created_at: '2026-12-01T10:00:00Z',
    content: 'Existing text',
  };

  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
  });

  afterEach(() => {
    window.SpeechRecognition = originalSR;
    window.webkitSpeechRecognition = originalWebkitSR;
  });

  it('hides mic button and shows Chrome/Edge hint when SpeechRecognition is unsupported', () => {
    window.SpeechRecognition = undefined;
    window.webkitSpeechRecognition = undefined;

    render(<PageEditor workspaceId="ws-1" item={baseItem} isEditor={true} />);

    expect(screen.queryByRole('button', { name: /Start dictation/i })).not.toBeInTheDocument();
    expect(screen.getByTestId('voice-unsupported-hint')).toHaveTextContent(
      'Voice input needs Chrome or Edge'
    );
  });

  it('requires accepting first-use notice before recording starts', () => {
    installMockSpeechRecognition();
    render(<PageEditor workspaceId="ws-1" item={baseItem} isEditor={true} />);

    fireEvent.click(screen.getByRole('button', { name: /Start dictation/i }));
    expect(screen.getByTestId('voice-privacy-notice')).toBeInTheDocument();
    expect(lastInstance).toBeNull();

    // Cancel keeps recording off
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByTestId('voice-privacy-notice')).not.toBeInTheDocument();
    expect(lastInstance).toBeNull();

    // Accept starts SpeechRecognition
    fireEvent.click(screen.getByRole('button', { name: /Start dictation/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Accept' }));
    expect(window.localStorage.getItem(VOICE_NOTICE_STORAGE_KEY)).toBe('true');
    expect(lastInstance).not.toBeNull();
    expect(lastInstance.start).toHaveBeenCalledTimes(1);
  });

  it('shows interim text as grey preview without saving, and inserts final transcript into editor', async () => {
    installMockSpeechRecognition();
    window.localStorage.setItem(VOICE_NOTICE_STORAGE_KEY, 'true');

    render(<PageEditor workspaceId="ws-1" item={baseItem} isEditor={true} />);

    fireEvent.click(screen.getByRole('button', { name: /Start dictation/i }));
    expect(lastInstance).not.toBeNull();

    // Interim result -> shown in preview only, NOT in editor content
    act(() => {
      lastInstance.onresult({
        resultIndex: 0,
        results: [{ isFinal: false, 0: { transcript: 'interim words' } }],
      });
    });

    expect(screen.getByTestId('voice-interim-preview')).toHaveTextContent('interim words');
    expect(screen.getByTestId('page-editor-content').textContent).not.toContain('interim words');

    // Final result -> inserted into editor
    act(() => {
      lastInstance.onresult({
        resultIndex: 0,
        results: [{ isFinal: true, 0: { transcript: 'final dictated sentence' } }],
      });
    });

    expect(screen.queryByTestId('voice-interim-preview')).not.toBeInTheDocument();
    expect(screen.getByTestId('page-editor-content').textContent).toContain(
      'final dictated sentence'
    );
  });

  it('shows error message on SpeechRecognition failure without losing inserted text', () => {
    installMockSpeechRecognition();
    window.localStorage.setItem(VOICE_NOTICE_STORAGE_KEY, 'true');

    render(<PageEditor workspaceId="ws-1" item={baseItem} isEditor={true} />);
    fireEvent.click(screen.getByRole('button', { name: /Start dictation/i }));

    act(() => {
      lastInstance.onresult({
        resultIndex: 0,
        results: [{ isFinal: true, 0: { transcript: 'Kept dictation' } }],
      });
      lastInstance.onerror({ error: 'not-allowed' });
    });

    expect(screen.getByTestId('voice-error-message')).toHaveTextContent(
      'Microphone permission denied.'
    );
    expect(screen.getByTestId('page-editor-content').textContent).toContain('Kept dictation');
  });

  it('does not render mic button for viewers (read-only)', () => {
    installMockSpeechRecognition();
    render(<PageEditor workspaceId="ws-1" item={baseItem} isEditor={false} />);

    expect(screen.queryByRole('button', { name: /Start dictation/i })).not.toBeInTheDocument();
    expect(screen.queryByTestId('voice-dictation-controls')).not.toBeInTheDocument();
  });
});
