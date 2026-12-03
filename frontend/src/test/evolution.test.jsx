import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { EvolutionTimeline } from '../components/EvolutionTimeline';

const sampleEvents = [
  {
    at: '2026-10-01T10:00:00Z',
    type: 'decision_created',
    actor_id: 'u-1',
    actor_name: 'Alice',
    title: 'Decision created: Primary DB',
    detail: "Decision created with initial status 'proposed'",
    source_ref: { entity_type: 'decision', entity_id: 'dec-1', label: 'Primary DB', restricted: false },
    highlights: null,
  },
  {
    at: '2026-10-02T12:00:00Z',
    type: 'version_created',
    actor_id: 'u-1',
    actor_name: 'Alice',
    title: 'Version 2 created: DB Notes',
    detail: 'Recorded version v2 — Added connection pool tuning',
    source_ref: {
      entity_type: 'note',
      entity_id: 'note-v2',
      version_number: 2,
      previous_version_id: 'note-v1',
      label: 'DB Notes (v2)',
      restricted: false,
    },
    highlights: null,
  },
  {
    at: '2026-10-03T15:30:00Z',
    type: 'decision_updated',
    actor_id: 'u-2',
    actor_name: 'Bob',
    title: 'Updated outcome, rationale',
    detail: 'Decision details updated: selected_outcome updated',
    source_ref: { entity_type: 'decision', entity_id: 'dec-1', label: 'Primary DB', restricted: false },
    highlights: {
      outcome_changed: true,
      rationale_changed: true,
      previous_outcome: 'MySQL',
      new_outcome: 'PostgreSQL 16',
      previous_rationale: 'Legacy default',
      new_rationale: 'Better JSONB indexing',
    },
  },
  {
    at: '2026-10-04T09:00:00Z',
    type: 'evidence_added',
    actor_id: 'u-2',
    actor_name: 'Bob',
    title: 'Evidence added: Restricted linked record',
    detail: 'Restricted linked record',
    source_ref: {
      entity_type: 'note',
      entity_id: null,
      label: 'Restricted linked record',
      restricted: true,
    },
    highlights: null,
  },
];

describe('M10 EvolutionTimeline Component', () => {
  it('renders vertical timeline in event order with icons, highlights, placeholders, and compare callback', () => {
    const onCompare = vi.fn();

    render(
      <MemoryRouter>
        <EvolutionTimeline
          events={sampleEvents}
          hasHistoryBeyondInitial={true}
          onCompareVersions={onCompare}
        />
      </MemoryRouter>
    );

    const items = screen.getAllByTestId('evolution-event-item');
    expect(items).toHaveLength(4);
    expect(items.map((el) => el.getAttribute('data-event-type'))).toEqual([
      'decision_created',
      'version_created',
      'decision_updated',
      'evidence_added',
    ]);

    // Outcome and rationale highlights (FR-094)
    expect(screen.getByText('Outcome changed')).toBeInTheDocument();
    expect(screen.getByText('Rationale changed')).toBeInTheDocument();
    expect(screen.getByText(/MySQL/)).toBeInTheDocument();
    expect(screen.getByText(/PostgreSQL 16/)).toBeInTheDocument();

    // Non-disclosing placeholder for restricted linked record
    expect(screen.getAllByText('Restricted linked record').length).toBeGreaterThanOrEqual(1);

    // Compare with previous button invokes handler with (previous_version_id, entity_id)
    const compareBtn = screen.getByRole('button', { name: /compare with previous/i });
    fireEvent.click(compareBtn);
    expect(onCompare).toHaveBeenCalledWith('note-v1', 'note-v2');
  });

  it('states cleanly when there is no history beyond v1 (UC-13)', () => {
    render(
      <MemoryRouter>
        <EvolutionTimeline
          events={[sampleEvents[0]]}
          hasHistoryBeyondInitial={false}
        />
      </MemoryRouter>
    );

    expect(screen.getByText(/No history beyond initial creation yet/i)).toBeInTheDocument();
  });
});
