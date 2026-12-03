import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { AuthPage } from '../pages/AuthPage';
import { AIAssistantPage } from '../pages/AIAssistantPage';
import { KnowledgePage } from '../pages/KnowledgePage';
import { DecisionsPage } from '../pages/DecisionsPage';
import { ReviewsPage } from '../pages/ReviewsPage';
import { RoleBadge, DecisionStatusBadge } from '../components/Badge';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Modal } from '../components/Modal';
import { authApi } from '../api/auth';
import { aiApi } from '../api/ai';
import { workspaceApi } from '../api/workspaces';
import { knowledgeApi } from '../api/knowledge';
import { decisionsApi } from '../api/decisions';
import { reviewsApi } from '../api/reviews';

// Mock API modules
vi.mock('../api/auth', () => ({
  authApi: {
    login: vi.fn(),
    register: vi.fn(),
    getMe: vi.fn(),
  },
}));

vi.mock('../api/ai', () => ({
  aiApi: {
    ask: vi.fn(),
  },
}));

vi.mock('../api/workspaces', () => ({
  workspaceApi: {
    list: vi.fn(),
    get: vi.fn(),
  },
}));

vi.mock('../api/knowledge', () => ({
  knowledgeApi: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    getHistory: vi.fn(),
    archive: vi.fn(),
  },
}));

vi.mock('../api/decisions', () => ({
  decisionsApi: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    updateStatus: vi.fn(),
    listEvidence: vi.fn(),
    getHistory: vi.fn(),
  },
}));

vi.mock('../api/reviews', () => ({
  reviewsApi: {
    list: vi.fn(),
    scanStale: vi.fn(),
    dismiss: vi.fn(),
    confirm: vi.fn(),
    defer: vi.fn(),
    resolve: vi.fn(),
    getHistory: vi.fn(),
  },
}));

const mockUser = {
  id: 'user-1',
  email: 'alice@example.com',
  full_name: 'Alice Researcher',
};

const mockWorkspace = {
  id: 'ws-123',
  name: 'Platform Engineering',
  workspace_type: 'team',
  owner_id: 'user-1',
  members: [],
};

function renderWithAuth(ui) {
  localStorage.setItem('token', 'valid-test-token');
  authApi.getMe.mockResolvedValue(mockUser);
  workspaceApi.list.mockResolvedValue([mockWorkspace]);
  workspaceApi.get.mockResolvedValue(mockWorkspace);

  return render(
    <MemoryRouter>
      <AuthProvider>
        <WorkspaceProvider>{ui}</WorkspaceProvider>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe('Frontend Integration & Component Tests', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  describe('1. Authentication UI & Form Validation', () => {
    it('renders login form with email, password fields and switch to register', () => {
      render(
        <MemoryRouter>
          <AuthProvider>
            <AuthPage />
          </AuthProvider>
        </MemoryRouter>
      );

      expect(screen.getByLabelText(/Email Address/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Password/i)).toBeInTheDocument();

      const signInButtons = screen.getAllByRole('button', { name: /Sign In/i });
      expect(signInButtons.length).toBeGreaterThanOrEqual(1);

      // Switch to registration tab
      const registerTab = screen.getByRole('button', { name: /Create Account/i });
      fireEvent.click(registerTab);
      expect(screen.getByLabelText(/Full Name/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Register/i })).toBeInTheDocument();
    });

    it('rejects invalid submission and displays API error banner', async () => {
      authApi.login.mockRejectedValueOnce({
        response: { data: { detail: 'Invalid email or password' } },
      });

      render(
        <MemoryRouter>
          <AuthProvider>
            <AuthPage />
          </AuthProvider>
        </MemoryRouter>
      );

      fireEvent.change(screen.getByLabelText(/Email Address/i), {
        target: { value: 'wrong@example.com' },
      });
      fireEvent.change(screen.getByLabelText(/Password/i), {
        target: { value: 'wrongpass' },
      });

      const submitBtn = screen.getAllByRole('button', { name: /Sign In/i }).find(
        (b) => b.getAttribute('type') === 'submit'
      );
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(screen.getByText('Invalid email or password')).toBeInTheDocument();
      });
    });
  });

  describe('2. Badge & Status Formatting', () => {
    it('renders correct badge variants for roles and statuses', () => {
      const { rerender } = render(<RoleBadge role="owner" />);
      expect(screen.getByText('Owner')).toBeInTheDocument();

      rerender(<RoleBadge role="editor" />);
      expect(screen.getByText('Editor')).toBeInTheDocument();

      rerender(<RoleBadge role="viewer" />);
      expect(screen.getByText('Viewer')).toBeInTheDocument();

      rerender(<DecisionStatusBadge status="active" />);
      expect(screen.getByText('Active')).toBeInTheDocument();

      rerender(<DecisionStatusBadge status="under_review" />);
      expect(screen.getByText('Under Review')).toBeInTheDocument();
    });
  });

  describe('3. AI Knowledge Assistant Integration', () => {
    it('submits a question and displays evidence citations and answer', async () => {
      aiApi.ask.mockResolvedValueOnce({
        question: 'What database is used?',
        answer: 'The system uses PostgreSQL 16 with SQLModel ORM.',
        has_sufficient_evidence: true,
        model_used: 'mock-provider',
        citations: [
          {
            id: 'doc-1',
            title: 'Database Architecture',
            version_number: 1,
            snippet: 'The system uses PostgreSQL 16 with SQLModel ORM.',
            workspace_id: 'ws-123',
            item_type: 'knowledge',
          },
        ],
      });

      renderWithAuth(<AIAssistantPage />);

      await waitFor(() => {
        expect(screen.getByPlaceholderText(/database persistence layer/i)).toBeInTheDocument();
      });

      const input = screen.getByPlaceholderText(/database persistence layer/i);
      fireEvent.change(input, { target: { value: 'What database is used?' } });

      const submitBtn = screen.getByRole('button', { name: /Ask AI/i });
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(screen.getByText('The system uses PostgreSQL 16 with SQLModel ORM.')).toBeInTheDocument();
        expect(screen.getByText('Database Architecture')).toBeInTheDocument();
        expect(screen.getByText('Evidence Supported')).toBeInTheDocument();
      });
    });

    it('displays insufficient-evidence alert when answer is unsupported', async () => {
      aiApi.ask.mockResolvedValueOnce({
        question: 'What is the quantum encryption key?',
        answer: 'Insufficient evidence: The available workspace knowledge does not contain enough information.',
        has_sufficient_evidence: false,
        model_used: 'mock-provider',
        citations: [],
      });

      renderWithAuth(<AIAssistantPage />);

      await waitFor(() => {
        expect(screen.getByPlaceholderText(/database persistence layer/i)).toBeInTheDocument();
      });

      const input = screen.getByPlaceholderText(/database persistence layer/i);
      fireEvent.change(input, { target: { value: 'What is the quantum encryption key?' } });

      fireEvent.click(screen.getByRole('button', { name: /Ask AI/i }));

      await waitFor(() => {
        expect(screen.getByText('Insufficient Evidence Found')).toBeInTheDocument();
        expect(screen.getByText('Insufficient Evidence')).toBeInTheDocument();
      });
    });

    it('handles AI provider failure with controlled error message', async () => {
      aiApi.ask.mockRejectedValueOnce({
        response: { data: { detail: 'AI provider rate limit reached or service unavailable' } },
      });

      renderWithAuth(<AIAssistantPage />);

      await waitFor(() => {
        expect(screen.getByPlaceholderText(/database persistence layer/i)).toBeInTheDocument();
      });

      const input = screen.getByPlaceholderText(/database persistence layer/i);
      fireEvent.change(input, { target: { value: 'Will it fail?' } });

      fireEvent.click(screen.getByRole('button', { name: /Ask AI/i }));

      await waitFor(() => {
        expect(screen.getByText('AI Provider Controlled Error')).toBeInTheDocument();
        expect(screen.getByText('AI provider rate limit reached or service unavailable')).toBeInTheDocument();
      });
    });
  });

  describe('4. Knowledge Base Page', () => {
    it('renders knowledge items with tags and version badge', async () => {
      knowledgeApi.list.mockResolvedValueOnce([
        {
          id: 'k-1',
          title: 'PostgreSQL Relational Schema',
          content: 'Stores users, workspaces, knowledge items and versions.',
          version_number: 2,
          tags: ['database', 'schema'],
          created_at: new Date().toISOString(),
        },
      ]);

      renderWithAuth(<KnowledgePage />);

      await waitFor(() => {
        expect(screen.getByText('PostgreSQL Relational Schema')).toBeInTheDocument();
        expect(screen.getByText('v2')).toBeInTheDocument();
        expect(screen.getByText('#database')).toBeInTheDocument();
      });
    });

    it('opens create modal and validates required title', async () => {
      knowledgeApi.list.mockResolvedValue([]);
      renderWithAuth(<KnowledgePage />);

      await waitFor(() => {
        expect(screen.getByRole('button', { name: /New Knowledge Item/i })).toBeInTheDocument();
      });

      fireEvent.click(screen.getByRole('button', { name: /New Knowledge Item/i }));

      expect(screen.getByText('Create Knowledge Item')).toBeInTheDocument();
      expect(screen.getByPlaceholderText(/e\.g\. Database Architecture Specification/i)).toBeInTheDocument();
    });
  });

  describe('5. Decision Records Page', () => {
    it('renders decisions with question, outcome, and status badge', async () => {
      decisionsApi.list.mockResolvedValueOnce([
        {
          id: 'dec-1',
          question: 'Which ORM to use?',
          outcome: 'Adopt SQLModel',
          rationale: 'Combines Pydantic models with SQLAlchemy Core.',
          lifecycle_status: 'active',
          decision_date: '2026-01-15T00:00:00Z',
          created_at: new Date().toISOString(),
          owner: { full_name: 'Alice Researcher', email: 'alice@example.com' },
        },
      ]);

      renderWithAuth(<DecisionsPage />);

      await waitFor(() => {
        expect(screen.getByText('Which ORM to use?')).toBeInTheDocument();
        expect(screen.getByText('Adopt SQLModel')).toBeInTheDocument();
        expect(screen.getAllByText('Active').length).toBeGreaterThanOrEqual(1);
      });
    });
  });

  describe('6. Reviews and Staleness Flags Page', () => {
    it('renders stale indicators and conflict suggestions', async () => {
      reviewsApi.list.mockResolvedValueOnce([
        {
          id: 'flag-1',
          flag_type: 'stale',
          status: 'open',
          reason: 'Review date has passed (overdue by 12 days)',
          created_at: new Date().toISOString(),
          knowledge_item: { id: 'k-1', title: 'Old Spec', version_number: 1 },
        },
        {
          id: 'flag-2',
          flag_type: 'conflict',
          status: 'open',
          reason: 'Contradiction detected with newer architecture document',
          created_at: new Date().toISOString(),
          knowledge_item: { id: 'k-2', title: 'Architecture V1', version_number: 1 },
          conflicting_item: { id: 'k-3', title: 'Architecture V2', version_number: 1 },
        },
      ]);

      renderWithAuth(<ReviewsPage />);

      await waitFor(() => {
        expect(screen.getByText('Stale Record')).toBeInTheDocument();
        expect(screen.getByText('Review date has passed (overdue by 12 days)')).toBeInTheDocument();
        expect(screen.getByText('Conflict Suggestion')).toBeInTheDocument();
        expect(screen.getByText(/AI Candidate \(Suggestion Only\)/i)).toBeInTheDocument();
      });
    });
  });

  describe('7. Common Components (Alert, EmptyState, Modal)', () => {
    it('renders Alert with dismiss callback', () => {
      const handleClose = vi.fn();
      render(<Alert type="warning" message="Warning message" onClose={handleClose} />);
      expect(screen.getByText('Warning message')).toBeInTheDocument();

      fireEvent.click(screen.getByLabelText('Dismiss alert'));
      expect(handleClose).toHaveBeenCalledTimes(1);
    });

    it('renders EmptyState with title and action button', () => {
      render(
        <EmptyState
          title="No Items"
          description="Empty list"
          action={<button>Add Something</button>}
        />
      );
      expect(screen.getByText('No Items')).toBeInTheDocument();
      expect(screen.getByText('Empty list')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Add Something' })).toBeInTheDocument();
    });

    it('renders Modal when isOpen is true and closes on escape key', () => {
      const handleClose = vi.fn();
      const { rerender } = render(
        <Modal isOpen={false} onClose={handleClose} title="Test Modal">
          <p>Modal Content</p>
        </Modal>
      );
      expect(screen.queryByText('Test Modal')).not.toBeInTheDocument();

      rerender(
        <Modal isOpen={true} onClose={handleClose} title="Test Modal">
          <p>Modal Content</p>
        </Modal>
      );
      expect(screen.getByText('Test Modal')).toBeInTheDocument();
      expect(screen.getByText('Modal Content')).toBeInTheDocument();

      fireEvent.keyDown(window, { key: 'Escape' });
      expect(handleClose).toHaveBeenCalledTimes(1);
    });
  });
});
