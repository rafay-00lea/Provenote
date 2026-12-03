import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { ContradictionCard } from '../components/ContradictionCard';
import { ContradictionsPage } from '../pages/ContradictionsPage';
import { authApi } from '../api/auth';
import { workspaceApi } from '../api/workspaces';
import { contradictionsApi } from '../api/contradictions';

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

vi.mock('../api/contradictions', () => ({
  contradictionsApi: {
    scan: vi.fn(),
    list: vi.fn(),
    get: vi.fn(),
    review: vi.fn(),
  },
}));

const sampleCandidate = {
  id: 'cand-1',
  workspace_id: 'ws-1',
  source_a_type: 'note',
  source_a_id: 'note-a',
  source_a_version: 2,
  source_a_title: 'Cache Policy',
  source_a_readable: true,
  statement_a: 'Always use Redis caching.',
  source_b_type: 'note',
  source_b_id: 'note-b',
  source_b_version: 1,
  source_b_title: 'Security Policy',
  source_b_readable: true,
  statement_b: 'Do not use Redis caching.',
  type: 'direct',
  confidence: 'high',
  explanation: 'Opposing polarity detected on the same topic across statements.',
  method: 'rule',
  status: 'suggested',
  is_suggestion: true,
  suggestion_label: 'suggestion',
};

describe('M8 Contradiction Detection UI', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders ContradictionCard with side-by-side sources, suggestion label, rationale requirement, and actions', () => {
    const onReview = vi.fn();
    const { rerender } = render(
      <MemoryRouter>
        <ContradictionCard candidate={sampleCandidate} isEditor={true} onReview={onReview} />
      </MemoryRouter>
    );

    expect(screen.getByText('Suggestion — not a fact')).toBeInTheDocument();
    expect(screen.getByText('high confidence')).toBeInTheDocument();
    expect(screen.getByText('Always use Redis caching.')).toBeInTheDocument();
    expect(screen.getByText('Do not use Redis caching.')).toBeInTheDocument();
    expect(screen.getByText('Cache Policy')).toBeInTheDocument();
    expect(screen.getByText('(v2)')).toBeInTheDocument();
    expect(screen.getByText('Security Policy')).toBeInTheDocument();

    // Clicking without rationale fails validation and does not call API
    fireEvent.click(screen.getByText('Confirm Contradiction'));
    expect(screen.getByText(/Rationale is required/i)).toBeInTheDocument();
    expect(onReview).not.toHaveBeenCalled();

    // Enter rationale and click Dismiss
    fireEvent.change(screen.getByLabelText('Review rationale'), {
      target: { value: 'Different environments' },
    });
    fireEvent.click(screen.getByText('Dismiss'));
    expect(onReview).toHaveBeenCalledWith('cand-1', {
      action: 'dismiss',
      rationale: 'Different environments',
    });

    // Viewers cannot submit review actions
    rerender(
      <MemoryRouter>
        <ContradictionCard candidate={sampleCandidate} isEditor={false} onReview={onReview} />
      </MemoryRouter>
    );
    expect(screen.queryByText('Confirm Contradiction')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Review rationale')).not.toBeInTheDocument();
  });

  it('renders ContradictionsPage, triggers scan and review actions via API', async () => {
    localStorage.setItem('token', 'valid-token');
    authApi.getMe.mockResolvedValue({ id: 'user-1', email: 'a@b.com', full_name: 'Alice' });
    const ws = { id: 'ws-1', name: 'Lab', type: 'team', owner_id: 'user-1', current_user_role: 'owner' };
    workspaceApi.list.mockResolvedValue([ws]);
    workspaceApi.get.mockResolvedValue(ws);

    contradictionsApi.list.mockResolvedValue([sampleCandidate]);
    contradictionsApi.scan.mockResolvedValue({
      scanned_pairs: 1,
      temporal_annotated_count: 0,
      temporal_annotations: [],
      candidates: [sampleCandidate],
    });
    contradictionsApi.review.mockResolvedValue({ ...sampleCandidate, status: 'confirmed' });

    render(
      <MemoryRouter>
        <AuthProvider>
          <WorkspaceProvider>
            <ContradictionsPage />
          </WorkspaceProvider>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Always use Redis caching.')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Run Contradiction Scan'));
    await waitFor(() => {
      expect(contradictionsApi.scan).toHaveBeenCalledWith('ws-1', {});
    });

    fireEvent.change(screen.getByLabelText('Review rationale'), {
      target: { value: 'Confirmed conflict' },
    });
    fireEvent.click(screen.getByText('Confirm Contradiction'));
    await waitFor(() => {
      expect(contradictionsApi.review).toHaveBeenCalledWith('ws-1', 'cand-1', {
        action: 'confirm',
        rationale: 'Confirmed conflict',
      });
    });
  });
});
