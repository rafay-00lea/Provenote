import { useState, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Search, BookOpen, GitBranch, CheckSquare, Clock } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { searchApi } from '../api/search';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';

const TYPE_OPTIONS = [
  { value: 'all', label: 'All' },
  { value: 'note', label: 'Notes' },
  { value: 'decision', label: 'Decisions' },
  { value: 'task', label: 'Tasks' },
];

function getTypeIcon(type) {
  if (type === 'decision') return <GitBranch className="w-4 h-4 text-purple-600 shrink-0" />;
  if (type === 'task') return <CheckSquare className="w-4 h-4 text-emerald-600 shrink-0" />;
  return <BookOpen className="w-4 h-4 text-blue-600 shrink-0" />;
}

function getResultHref(item) {
  if (item.type === 'decision') return `/decisions/${item.id}`;
  if (item.type === 'task') return `/tasks/${item.id}`;
  return `/knowledge/${item.id}`;
}

function renderSnippet(snippet = '') {
  const parts = snippet.split(/(<mark>.*?<\/mark>)/gi);
  return parts.map((part, idx) => {
    const match = part.match(/^<mark>(.*?)<\/mark>$/i);
    if (match) {
      return (
        <mark key={idx} className="bg-amber-200 text-slate-900 px-0.5 rounded">
          {match[1]}
        </mark>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function SearchPage() {
  const { activeWorkspace } = useWorkspace();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialQ = searchParams.get('q') || '';

  const [queryInput, setQueryInput] = useState(initialQ);
  const [typeFilter, setTypeFilter] = useState('all');
  const [tagFilter, setTagFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [authorFilter, setAuthorFilter] = useState('');
  const [asOf, setAsOf] = useState('');
  const [page, setPage] = useState(1);

  const [data, setData] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    async function runSearch() {
      if (!activeWorkspace) return;
      try {
        const params = { q: queryInput.trim(), type: typeFilter, page, limit: 20 };
        if (tagFilter.trim()) params.tag = tagFilter.trim();
        if (statusFilter.trim()) params.status = statusFilter.trim();
        if (authorFilter.trim()) params.author = authorFilter.trim();
        if (asOf) params.as_of = new Date(asOf).toISOString();
        const res = await searchApi.search(activeWorkspace.id, params);
        if (active) {
          setData(res);
          setError(null);
        }
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Search failed');
      } finally {
        if (active) setIsLoading(false);
      }
    }
    runSearch();
    return () => {
      active = false;
    };
  }, [activeWorkspace, queryInput, typeFilter, tagFilter, statusFilter, authorFilter, asOf, page]);

  const handleSubmit = (e) => {
    e.preventDefault();
    setPage(1);
    setSearchParams(queryInput.trim() ? { q: queryInput.trim() } : {});
  };

  const items = data?.items || [];
  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.limit)) : 1;

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <Search className="w-6 h-6 text-blue-600" />
          Workspace Search
        </h1>
        <p className="text-sm text-slate-500">
          Keyword and time-scoped search across authorized notes, decisions, and tasks.
        </p>
      </div>

      {/* Search & Filters */}
      <form onSubmit={handleSubmit} className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3">
        <div className="flex gap-2">
          <input
            type="text"
            aria-label="Search keyword"
            value={queryInput}
            onChange={(e) => {
              setQueryInput(e.target.value);
              setPage(1);
            }}
            placeholder="Search titles, content, outcomes, tasks..."
            className="flex-1 px-3.5 py-2 rounded-lg border border-slate-200 text-sm"
          />
          <button
            type="submit"
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium transition"
          >
            Search
          </button>
        </div>

        {/* Type filter chips */}
        <div className="flex flex-wrap items-center gap-2">
          {TYPE_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => {
                setTypeFilter(opt.value);
                setPage(1);
              }}
              className={`px-3 py-1 rounded-full text-xs font-medium border transition ${
                typeFilter === opt.value
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 text-xs">
          <input
            type="text"
            aria-label="Filter by tag"
            value={tagFilter}
            onChange={(e) => {
              setTagFilter(e.target.value);
              setPage(1);
            }}
            placeholder="Tag..."
            className="px-3 py-1.5 rounded-lg border border-slate-200"
          />
          <input
            type="text"
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            placeholder="Status (active, todo...)"
            className="px-3 py-1.5 rounded-lg border border-slate-200"
          />
          <input
            type="text"
            aria-label="Filter by author"
            value={authorFilter}
            onChange={(e) => {
              setAuthorFilter(e.target.value);
              setPage(1);
            }}
            placeholder="Author..."
            className="px-3 py-1.5 rounded-lg border border-slate-200"
          />
          <input
            type="datetime-local"
            aria-label="As-of cutoff"
            value={asOf}
            onChange={(e) => {
              setAsOf(e.target.value);
              setPage(1);
            }}
            className="px-3 py-1.5 rounded-lg border border-slate-200"
          />
        </div>
      </form>

      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {isLoading ? (
        <LoadingSpinner text="Searching workspace..." />
      ) : (
        <div className="space-y-4">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>
              {data?.total || 0} result(s) found
              {data?.time_basis ? ` • Basis: ${data.time_basis}` : ''}
            </span>
            {totalPages > 1 && (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="px-2.5 py-1 rounded border border-slate-200 disabled:opacity-40"
                >
                  Prev
                </button>
                <span>
                  Page {page} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                  className="px-2.5 py-1 rounded border border-slate-200 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            )}
          </div>

          {items.length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
              No authorized records matched your search criteria.
            </div>
          ) : (
            <ul className="space-y-3" data-testid="search-results-list">
              {items.map((item) => (
                <li
                  key={`${item.type}-${item.id}`}
                  className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <Link
                      to={getResultHref(item)}
                      className="inline-flex items-center gap-2 text-sm font-semibold text-blue-600 hover:underline"
                    >
                      {getTypeIcon(item.type)}
                      <span>{item.title}</span>
                    </Link>
                    <div className="flex items-center gap-2">
                      <Badge variant="default" size="xs">
                        {item.type}
                      </Badge>
                      {item.version_number != null && (
                        <Badge variant="primary" size="xs">
                          v{item.version_number}
                        </Badge>
                      )}
                      {item.status && (
                        <Badge variant="default" size="xs">
                          {item.status}
                        </Badge>
                      )}
                    </div>
                  </div>
                  {item.snippet && (
                    <p className="text-xs text-slate-700 leading-relaxed">
                      {renderSnippet(item.snippet)}
                    </p>
                  )}
                  <div className="flex items-center gap-3 text-[11px] text-slate-400">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="w-3 h-3" /> {new Date(item.last_modified).toLocaleString()}
                    </span>
                    {item.author_name && <span>By {item.author_name}</span>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
