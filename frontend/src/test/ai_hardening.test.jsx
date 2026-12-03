import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { AIAssistantPage } from '../pages/AIAssistantPage';
import { authApi } from '../api/auth';
import { workspaceApi } from '../api/workspaces';
import { aiApi } from '../api/ai';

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

vi.mock('../api/ai', () => ({
  aiApi: {
    ask: vi.fn(),
    summarize: vi.fn(),
    submitFeedback: vi.fn(),
  },
}));

describe('M7 Grounded AI Assistant Hardening UI', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('supports scope selection, shows validated sources indicator, and submits unsupported claim feedback', async () => {
    localStorage.setItem('token', 'valid-token');
    authApi.getMe.mockResolvedValue({ id: 'u1', email: 'a@b.com', full_name: 'Alice' });
    const ws = { id: 'ws-1', name: 'Engineering', type: 'team', owner_id: 'u1', current_user_role: 'viewer' };
    workspaceApi.list.mockResolvedValue([ws]);
    workspaceApi.get.mockResolvedValue(ws);

    aiApi.ask.mockResolvedValue({
      question: 'What cache is used?',
      answer: 'Redis is used.',
      has_sufficient_evidence: true,
      validated_sources: true,
      model_used: 'mock-provider',
      interaction_id: 'int-1',
      citations: [
        {
          id: 'note-1',
          title: 'Cache Architecture',
          version_number: 2,
          snippet: 'Use Redis for caching.',
          workspace_id: 'ws-1',
          entity_type: 'knowledge_item',
        },
      ],
    });
    aiApi.submitFeedback.mockResolvedValue({ id: 'fb-1' });

    render(
      <MemoryRouter>
        <AuthProvider>
          <WorkspaceProvider>
            <AIAssistantPage />
          </WorkspaceProvider>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText('AI scope')).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('AI scope'), { target: { value: 'tag' } });
    fireEvent.change(screen.getByLabelText('Scope tag'), { target: { value: 'cache' } });
    fireEvent.change(screen.getByPlaceholderText(/What database persistence/i), {
      target: { value: 'What cache is used?' },
    });
    fireEvent.click(screen.getByRole('button', { name: /ask ai/i }));

    await waitFor(() => {
      expect(aiApi.ask).toHaveBeenCalledWith('ws-1', 'What cache is used?', {
        scope_type: 'tag',
        scope_tag: 'cache',
      });
      expect(screen.getByText('Validated sources')).toBeInTheDocument();
      expect(screen.getByRole('link', { name: /Cache Architecture/i })).toHaveAttribute(
        'href',
        '/knowledge/note-1'
      );
    });

    fireEvent.click(screen.getByRole('button', { name: /report unsupported claim/i }));
    await waitFor(() => {
      expect(aiApi.submitFeedback).toHaveBeenCalledWith('ws-1', 'int-1', {
        rating: 'down',
        unsupported_claim: true,
        notes: 'User reported unsupported claim',
      });
      expect(screen.getByText('Unsupported claim reported.')).toBeInTheDocument();
    });
  });
});
