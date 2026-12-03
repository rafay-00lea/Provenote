import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { BookOpen, Plus, Search, Tag, Calendar, Archive, FileText } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { knowledgeApi } from '../api/knowledge';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { EmptyState } from '../components/EmptyState';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';

export function KnowledgePage() {
  const { activeWorkspace, isEditor } = useWorkspace();
  const [items, setItems] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [tagFilter, setTagFilter] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Create Modal State
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [createTitle, setCreateTitle] = useState('');
  const [createContent, setCreateContent] = useState('');
  const [createTags, setCreateTags] = useState('');
  const [createSources, setCreateSources] = useState('');
  const [createReviewDate, setCreateReviewDate] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [createError, setCreateError] = useState(null);

  const fetchItems = useCallback(async () => {
    if (!activeWorkspace) return;
    setIsLoading(true);
    setError(null);
    try {
      const params = {};
      if (searchTerm.trim()) params.query = searchTerm.trim();
      if (tagFilter.trim()) params.tag = tagFilter.trim();

      const data = await knowledgeApi.list(activeWorkspace.id, params);
      setItems(Array.isArray(data) ? data : (data.items || []));
    } catch (err) {
      console.error('Failed to load knowledge items:', err);
      setError(err.response?.data?.detail || 'Failed to load knowledge items');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, searchTerm, tagFilter]);

  useEffect(() => {
    fetchItems();
  }, [fetchItems]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!createTitle.trim()) {
      setCreateError('Title is required');
      return;
    }
    setIsSubmitting(true);
    setCreateError(null);

    const tagsArray = createTags
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);
    const sourcesArray = createSources
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    const payload = {
      title: createTitle.trim(),
      content: createContent,
      tags: tagsArray,
      source_references: sourcesArray,
      review_date: createReviewDate ? new Date(createReviewDate).toISOString() : null,
    };

    try {
      await knowledgeApi.create(activeWorkspace.id, payload);
      setSuccessMsg('Knowledge item created successfully!');
      setIsCreateOpen(false);
      setCreateTitle('');
      setCreateContent('');
      setCreateTags('');
      setCreateSources('');
      setCreateReviewDate('');
      fetchItems();
    } catch (err) {
      console.error('Create knowledge item failed:', err);
      setCreateError(err.response?.data?.detail || 'Failed to create knowledge item');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!activeWorkspace) {
    return (
      <div className="p-8">
        <Alert type="warning" message="Select a workspace to view knowledge items." />
      </div>
    );
  }

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Knowledge Base</h1>
          <p className="text-slate-500 text-sm mt-0.5">
            Manage version-controlled architectural knowledge and documentation in {activeWorkspace.name}
          </p>
        </div>
        {isEditor && (
          <button
            type="button"
            onClick={() => {
              setCreateError(null);
              setIsCreateOpen(true);
            }}
            className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition shadow-sm self-start sm:self-auto"
          >
            <Plus className="w-4 h-4" />
            New Knowledge Item
          </button>
        )}
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {/* Search and Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3 top-3 text-slate-400" />
          <input
            type="text"
            placeholder="Search by title, content, or keyword..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
          />
        </div>
        <div className="relative w-full sm:w-64">
          <Tag className="w-4 h-4 absolute left-3 top-3 text-slate-400" />
          <input
            type="text"
            placeholder="Filter by tag..."
            value={tagFilter}
            onChange={(e) => setTagFilter(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
          />
        </div>
      </div>

      {/* Content list */}
      {isLoading ? (
        <LoadingSpinner text="Fetching knowledge items..." />
      ) : items.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="No knowledge items found"
          description={
            searchTerm || tagFilter
              ? "No items match your search filters."
              : "Start by recording the first piece of architectural knowledge."
          }
          action={
            isEditor && (
              <button
                type="button"
                onClick={() => setIsCreateOpen(true)}
                className="inline-flex items-center gap-2 px-3.5 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 transition"
              >
                <Plus className="w-4 h-4" />
                Add Item
              </button>
            )
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((item) => (
            <Link
              key={item.id}
              to={`/knowledge/${item.id}`}
              className="block p-5 bg-white rounded-xl border border-slate-200 hover:border-blue-300 hover:shadow-md transition group"
            >
              <div className="flex items-start justify-between gap-3 mb-2">
                <h3 className="text-base font-semibold text-slate-900 group-hover:text-blue-600 transition">
                  {item.title}
                </h3>
                <span className="shrink-0 text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-mono">
                  v{item.version_number || 1}
                </span>
              </div>
              <p className="text-slate-600 text-sm line-clamp-2 mb-4 font-normal">
                {item.content || <span className="italic text-slate-400">No content provided</span>}
              </p>

              <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-slate-100 text-xs text-slate-400">
                {item.tags && item.tags.length > 0 ? (
                  item.tags.map((tag) => (
                    <span
                      key={tag}
                      className="inline-flex items-center px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium"
                    >
                      #{tag}
                    </span>
                  ))
                ) : (
                  <span className="text-slate-400">No tags</span>
                )}
                {item.is_archived && (
                  <span className="inline-flex items-center gap-1 text-rose-600 bg-rose-50 px-2 py-0.5 rounded">
                    <Archive className="w-3 h-3" /> Archived
                  </span>
                )}
                <span className="ml-auto flex items-center gap-1 text-slate-400">
                  <Calendar className="w-3 h-3" />
                  {new Date(item.created_at).toLocaleDateString()}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {/* Create Modal */}
      <Modal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} title="Create Knowledge Item" maxWidth="max-w-2xl">
        <form onSubmit={handleCreate} className="space-y-4">
          {createError && <Alert type="error" message={createError} onClose={() => setCreateError(null)} />}

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Title <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={createTitle}
              onChange={(e) => setCreateTitle(e.target.value)}
              placeholder="e.g. Database Architecture Specification"
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Content</label>
            <textarea
              rows={6}
              value={createContent}
              onChange={(e) => setCreateContent(e.target.value)}
              placeholder="Provide detailed description, specifications, or architectural background..."
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 font-sans"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Tags (comma separated)</label>
              <input
                type="text"
                value={createTags}
                onChange={(e) => setCreateTags(e.target.value)}
                placeholder="architecture, postgresql, database"
                className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Review Date</label>
              <input
                type="date"
                value={createReviewDate}
                onChange={(e) => setCreateReviewDate(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Source References (comma separated URLs or docs)</label>
            <input
              type="text"
              value={createSources}
              onChange={(e) => setCreateSources(e.target.value)}
              placeholder="https://wiki.internal/db-spec, RFC-104"
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsCreateOpen(false)}
              className="px-4 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50"
            >
              {isSubmitting ? 'Creating...' : 'Create Item'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
