import { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { GitCompareArrows, RefreshCw } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { contradictionsApi } from '../api/contradictions';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { ContradictionCard } from '../components/ContradictionCard';

export function ContradictionsPage() {
  const { activeWorkspace, isEditor } = useWorkspace();
  const [searchParams] = useSearchParams();
  const noteIdFilter = searchParams.get('note_id') || '';

  const [candidates, setCandidates] = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isScanning, setIsScanning] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    if (!activeWorkspace) return;
    let active = true;
    const params = {};
    if (statusFilter) params.status = statusFilter;
    if (typeFilter) params.type = typeFilter;
    if (noteIdFilter) params.note_id = noteIdFilter;

    contradictionsApi
      .list(activeWorkspace.id, params)
      .then((data) => {
        if (active) {
          setCandidates(Array.isArray(data) ? data : []);
          setError(null);
        }
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Failed to load contradictions');
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [activeWorkspace, statusFilter, typeFilter, noteIdFilter, reloadTick]);

  const handleScan = async () => {
    if (!activeWorkspace) return;
    setIsScanning(true);
    setError(null);
    try {
      const payload = noteIdFilter ? { note_id: noteIdFilter } : {};
      const res = await contradictionsApi.scan(activeWorkspace.id, payload);
      setSuccessMsg(
        `Scanned ${res.scanned_pairs} pair(s): ${res.candidates?.length || 0} active suggestion(s)` +
          (res.temporal_annotated_count ? `, ${res.temporal_annotated_count} temporal separation(s)` : '')
      );
      setReloadTick((t) => t + 1);
    } catch (err) {
      setError(err.response?.data?.detail || 'Contradiction scan failed');
    } finally {
      setIsScanning(false);
    }
  };

  const handleReview = async (candidateId, payload) => {
    if (!activeWorkspace) return;
    setBusyId(candidateId);
    setError(null);
    try {
      await contradictionsApi.review(activeWorkspace.id, candidateId, payload);
      setSuccessMsg(`Recorded '${payload.action}' decision without altering unconfirmed records.`);
      setReloadTick((t) => t + 1);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to save contradiction review');
    } finally {
      setBusyId(null);
    }
  };

  if (!activeWorkspace) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to inspect contradiction candidates."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <GitCompareArrows className="w-6 h-6 text-rose-600" />
            Contradiction Detection
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Rule-based & explainable contradiction candidates. Every candidate is a suggestion requiring human review.
          </p>
        </div>

        {isEditor && (
          <button
            type="button"
            disabled={isScanning}
            onClick={handleScan}
            className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white rounded-lg text-sm font-medium transition shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${isScanning ? 'animate-spin' : ''}`} />
            {isScanning ? 'Scanning...' : 'Run Contradiction Scan'}
          </button>
        )}
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center gap-3">
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
        >
          <option value="">All Statuses</option>
          <option value="suggested">Suggested</option>
          <option value="confirmed">Confirmed</option>
          <option value="dismissed">Dismissed</option>
          <option value="deferred">Deferred</option>
          <option value="resolved">Resolved</option>
        </select>

        <select
          aria-label="Filter by type"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
        >
          <option value="">All Types</option>
          <option value="direct">Direct Polarity</option>
          <option value="numeric">Numeric Mismatch</option>
          <option value="decision_vs_evidence">Decision vs Evidence</option>
          <option value="temporal">Temporal</option>
        </select>
      </div>

      {isLoading ? (
        <LoadingSpinner text="Loading contradiction candidates..." />
      ) : candidates.length === 0 ? (
        <EmptyState
          icon={GitCompareArrows}
          title="No contradiction candidates"
          description="Run a workspace scan to surface conflicting statements across notes and decisions."
        />
      ) : (
        <div className="space-y-4">
          {candidates.map((c) => (
            <ContradictionCard
              key={c.id}
              candidate={c}
              isEditor={isEditor}
              busy={busyId === c.id}
              onReview={handleReview}
            />
          ))}
        </div>
      )}
    </div>
  );
}
