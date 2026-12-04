import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  ArrowLeft,
  Edit3,
  Archive,
  History,
  GitCompare,
  Calendar,
  Clock,
  Tag,
  ExternalLink,
  CheckCircle,
  CheckSquare,
  FolderKanban,
  Sparkles,
} from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { knowledgeApi } from '../api/knowledge';
import { decisionsApi } from '../api/decisions';
import { tasksApi } from '../api/tasks';
import { contradictionsApi } from '../api/contradictions';
import { evolutionApi } from '../api/evolution';
import { aiApi } from '../api/ai';
import { notebooksApi } from '../api/notebooks';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';
import { TaskSuggestionPanel } from '../components/TaskSuggestionPanel';
import { EvolutionTimeline } from '../components/EvolutionTimeline';
import { LinksPanel } from '../components/LinksPanel';
import { PageEditor } from '../components/PageEditor';
import { AttachmentsPanel } from '../components/AttachmentsPanel';

export function KnowledgeDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { activeWorkspace, isEditor } = useWorkspace();

  const [item, setItem] = useState(null);
  const [draft, setDraft] = useState(null);
  const [history, setHistory] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Edit Modal State
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [editTitle, setEditTitle] = useState('');
  const [editContent, setEditContent] = useState('');
  const [editTags, setEditTags] = useState('');
  const [editSources, setEditSources] = useState('');
  const [editReviewDate, setEditReviewDate] = useState('');
  const [isUpdating, setIsUpdating] = useState(false);
  const [editError, setEditError] = useState(null);

  // Historical Retrieval Filter State
  const [cutoffTime, setCutoffTime] = useState('');
  const [historicalData, setHistoricalData] = useState(null);
  const [isCutoffLoading, setIsCutoffLoading] = useState(false);

  // Compare Modal State
  const [isCompareOpen, setIsCompareOpen] = useState(false);
  const [compareTargetId, setCompareTargetId] = useState('');
  const [compareResult, setCompareResult] = useState(null);
  const [isComparing, setIsComparing] = useState(false);

  // M11: Task & Project conversion state
  const [suggestions, setSuggestions] = useState([]);
  const [linkedTasks, setLinkedTasks] = useState([]);
  const [contradictionCount, setContradictionCount] = useState(0);
  const [evolution, setEvolution] = useState(null);
  const [linkTargets, setLinkTargets] = useState([]);
  const [activeTab, setActiveTab] = useState('overview');
  const [busySuggestionId, setBusySuggestionId] = useState(null);
  const [isScanningTasks, setIsScanningTasks] = useState(false);
  const [isConvertOpen, setIsConvertOpen] = useState(false);
  const [convertTitle, setConvertTitle] = useState('');
  const [isSummaryOpen, setIsSummaryOpen] = useState(false);
  const [summaryData, setSummaryData] = useState(null);
  const [isSummarizing, setIsSummarizing] = useState(false);
  const [newTagInput, setNewTagInput] = useState('');
  const [isUpdatingTags, setIsUpdatingTags] = useState(false);

  const fetchDetail = useCallback(async () => {
    if (!activeWorkspace || !id) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await knowledgeApi.get(activeWorkspace.id, id);
      setItem(data);
      setEditTitle(data.title || '');
      setEditContent(data.content || '');
      setEditTags((data.tags || []).join(', '));
      setEditSources((data.source_references || []).join(', '));
      setEditReviewDate(data.review_date ? data.review_date.slice(0, 10) : '');

      // Also fetch full version history, linked tasks, pending suggestions, contradictions, evolution, draft, and link targets
      const [historyData, tasksData, sugData, contData, evoData, draftData, notesList, decsList] = await Promise.all([
        knowledgeApi.getHistory(activeWorkspace.id, id),
        tasksApi.listTasks(activeWorkspace.id, { source_type: 'note', source_id: id }).catch(() => []),
        tasksApi.listNoteSuggestions(activeWorkspace.id, id, 'suggested').catch(() => []),
        contradictionsApi.list(activeWorkspace.id, { note_id: id, status: 'suggested' }).catch(() => []),
        evolutionApi.getNoteEvolution(activeWorkspace.id, data.root_item_id || id).catch(() => null),
        isEditor ? notebooksApi.getDraft(activeWorkspace.id, data.root_item_id || id).catch(() => null) : Promise.resolve(null),
        knowledgeApi.list(activeWorkspace.id).catch(() => []),
        decisionsApi.list(activeWorkspace.id).catch(() => []),
      ]);
      setHistory(Array.isArray(historyData) ? historyData : []);
      setLinkedTasks(Array.isArray(tasksData) ? tasksData : []);
      setSuggestions(Array.isArray(sugData) ? sugData : []);
      setContradictionCount(Array.isArray(contData) ? contData.length : 0);
      setEvolution(evoData);
      setDraft(draftData);
      const nArr = Array.isArray(notesList) ? notesList : (notesList?.items || []);
      const dArr = Array.isArray(decsList) ? decsList : [];
      setLinkTargets([
        ...nArr.map((n) => ({ type: 'note', id: n.root_item_id || n.id, title: n.title })),
        ...dArr.map((d) => ({ type: 'decision', id: d.id, title: d.title })),
      ]);
    } catch (err) {
      console.error('Failed to load knowledge item detail:', err);
      setError(err.response?.data?.detail || 'Failed to load knowledge item');
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, id, isEditor]);

  useEffect(() => {
    fetchDetail();
  }, [fetchDetail]);

  const handleUpdate = async (e) => {
    e.preventDefault();
    if (!editTitle.trim()) {
      setEditError('Title is required');
      return;
    }
    setIsUpdating(true);
    setEditError(null);

    const tagsArray = editTags
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);
    const sourcesArray = editSources
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    const payload = {
      title: editTitle.trim(),
      content: editContent,
      tags: tagsArray,
      source_references: sourcesArray,
      review_date: editReviewDate ? new Date(editReviewDate).toISOString() : null,
    };

    try {
      const updated = await knowledgeApi.update(activeWorkspace.id, id, payload);
      setSuccessMsg('Knowledge item updated! A new immutable version was created.');
      setIsEditOpen(false);
      // Navigate if ID changed due to versioning
      if (updated.id && updated.id !== id) {
        navigate(`/knowledge/${updated.id}`);
      } else {
        fetchDetail();
      }
    } catch (err) {
      console.error('Update failed:', err);
      setEditError(err.response?.data?.detail || 'Failed to update item');
    } finally {
      setIsUpdating(false);
    }
  };

  const handleArchive = async () => {
    if (!confirm('Are you sure you want to archive this item?')) return;
    try {
      await knowledgeApi.archive(activeWorkspace.id, id);
      setSuccessMsg('Item archived successfully');
      fetchDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to archive item');
    }
  };

  const handleHistoricalRetrieval = async () => {
    if (!cutoffTime) return;
    setIsCutoffLoading(true);
    try {
      const res = await knowledgeApi.get(activeWorkspace.id, id, {
        cutoff_time: new Date(cutoffTime).toISOString(),
      });
      setHistoricalData(res);
    } catch (err) {
      setError(err.response?.data?.detail || 'Historical record not found before cutoff time');
    } finally {
      setIsCutoffLoading(false);
    }
  };

  const handleCompare = async () => {
    if (!compareTargetId) return;
    setIsComparing(true);
    try {
      const diff = await knowledgeApi.compare(activeWorkspace.id, id, compareTargetId);
      setCompareResult(diff);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate version comparison');
    } finally {
      setIsComparing(false);
    }
  };

  const handleComparePair = async (prevVersionId, currentVersionId) => {
    setCompareTargetId(prevVersionId);
    setCompareResult(null);
    setIsCompareOpen(true);
    setIsComparing(true);
    try {
      const diff = await knowledgeApi.compare(
        activeWorkspace.id,
        prevVersionId,
        currentVersionId || id
      );
      setCompareResult(diff);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate version comparison');
    } finally {
      setIsComparing(false);
    }
  };

  const handleScanSuggestions = async () => {
    setIsScanningTasks(true);
    setError(null);
    try {
      const res = await tasksApi.scanNoteSuggestions(activeWorkspace.id, id);
      setSuggestions(Array.isArray(res) ? res : []);
      setSuccessMsg(`Scanned note: ${res?.length || 0} pending action-item suggestion(s).`);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to scan note for action items');
    } finally {
      setIsScanningTasks(false);
    }
  };

  const handleAcceptSuggestion = async (suggestionId) => {
    setBusySuggestionId(suggestionId);
    try {
      await tasksApi.acceptSuggestion(activeWorkspace.id, suggestionId, {});
      setSuccessMsg('Task created from suggestion.');
      await fetchDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to accept suggestion');
    } finally {
      setBusySuggestionId(null);
    }
  };

  const handleRejectSuggestion = async (suggestionId) => {
    setBusySuggestionId(suggestionId);
    try {
      await tasksApi.rejectSuggestion(activeWorkspace.id, suggestionId);
      setSuccessMsg('Suggestion rejected.');
      await fetchDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to reject suggestion');
    } finally {
      setBusySuggestionId(null);
    }
  };

  const handleConvertToTask = async (e) => {
    e.preventDefault();
    try {
      await tasksApi.createTaskFromSource(activeWorkspace.id, {
        source_type: 'note',
        source_id: id,
        selected_text: convertTitle.trim() || item.title,
        title: convertTitle.trim() || `Follow up: ${item.title}`,
      });
      setIsConvertOpen(false);
      setConvertTitle('');
      setSuccessMsg('Task created and linked to this note.');
      await fetchDetail();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to convert note to task');
    }
  };

  const handleCreateProjectFromNote = async () => {
    try {
      const res = await tasksApi.createProjectFromNote(activeWorkspace.id, { note_id: id });
      navigate(`/projects/${res.project.id}`);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create project from note');
    }
  };

  const handleSummarizeNote = async () => {
    setIsSummaryOpen(true);
    setIsSummarizing(true);
    setSummaryData(null);
    try {
      const res = await aiApi.summarize(activeWorkspace.id, {
        scope_type: 'note',
        scope_id: item.root_item_id || item.id,
      });
      setSummaryData(res);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate AI summary');
      setIsSummaryOpen(false);
    } finally {
      setIsSummarizing(false);
    }
  };

  const handleSaveTags = async (nextTags) => {
    if (!activeWorkspace || !item) return;
    setIsUpdatingTags(true);
    setError(null);
    try {
      const updated = await notebooksApi.updatePageTags(
        activeWorkspace.id,
        item.root_item_id || item.id,
        nextTags
      );
      setItem(updated);
      setEditTags((updated.tags || []).join(', '));
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to update tags');
    } finally {
      setIsUpdatingTags(false);
    }
  };

  const handleAddTag = async (e) => {
    e.preventDefault();
    const tag = newTagInput.trim();
    if (!tag || !item) return;
    const existing = item.tags || [];
    if (existing.some((t) => t.toLowerCase() === tag.toLowerCase())) {
      setNewTagInput('');
      return;
    }
    setNewTagInput('');
    await handleSaveTags([...existing, tag]);
  };

  const handleRemoveTag = async (tagToRemove) => {
    if (!item) return;
    await handleSaveTags((item.tags || []).filter((t) => t !== tagToRemove));
  };

  if (isLoading) {
    return (
      <div className="p-8">
        <LoadingSpinner text="Loading knowledge item..." />
      </div>
    );
  }

  if (error || !item) {
    return (
      <div className="p-8 max-w-4xl mx-auto space-y-4">
        <Alert type="error" message={error || 'Item not found'} />
        <Link to="/knowledge" className="inline-flex items-center gap-2 text-sm text-blue-600 hover:underline">
          <ArrowLeft className="w-4 h-4" /> Back to Knowledge Base
        </Link>
      </div>
    );
  }

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      {/* Top back button and action bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <Link
          to="/knowledge"
          className="inline-flex items-center gap-2 text-sm font-medium text-slate-500 hover:text-slate-800 transition"
        >
          <ArrowLeft className="w-4 h-4" /> Back to Knowledge Base
        </Link>
        <div className="flex items-center gap-2 flex-wrap">
          {isEditor && (
            <>
              <button
                type="button"
                onClick={() => {
                  setEditError(null);
                  setIsEditOpen(true);
                }}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition"
              >
                <Edit3 className="w-4 h-4" /> Edit Item
              </button>
              {!item.is_archived && (
                <button
                  type="button"
                  onClick={handleArchive}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 border border-slate-300 hover:bg-slate-100 text-slate-700 rounded-lg text-sm font-medium transition"
                >
                  <Archive className="w-4 h-4" /> Archive
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  const sel = typeof window !== 'undefined' ? window.getSelection()?.toString()?.trim() : '';
                  setConvertTitle(sel || item.title);
                  setIsConvertOpen(true);
                }}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 rounded-lg text-sm font-medium transition"
              >
                <CheckSquare className="w-4 h-4" /> Convert to Task
              </button>
              <button
                type="button"
                onClick={handleScanSuggestions}
                disabled={isScanningTasks}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 rounded-lg text-sm font-medium transition"
              >
                <Sparkles className="w-4 h-4" /> {isScanningTasks ? 'Scanning...' : 'Scan Action Items'}
              </button>
              <button
                type="button"
                onClick={handleCreateProjectFromNote}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 border border-purple-200 bg-purple-50 hover:bg-purple-100 text-purple-700 rounded-lg text-sm font-medium transition"
              >
                <FolderKanban className="w-4 h-4" /> Create Project from Note
              </button>
            </>
          )}
          {history.length > 1 && (
            <button
              type="button"
              onClick={() => {
                setCompareResult(null);
                setIsCompareOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 rounded-lg text-sm font-medium transition"
            >
              <GitCompare className="w-4 h-4" /> Compare Versions
            </button>
          )}
          <button
            type="button"
            onClick={handleSummarizeNote}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 rounded-lg text-sm font-medium transition"
          >
            <Sparkles className="w-4 h-4 text-indigo-600" /> Summarize (AI)
          </button>
        </div>
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}

      <div className="flex items-center gap-2 border-b border-slate-200 pb-2" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'overview'}
          onClick={() => setActiveTab('overview')}
          className={`px-4 py-1.5 rounded-lg text-sm font-medium transition ${
            activeTab === 'overview'
              ? 'bg-blue-600 text-white'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          Overview
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'evolution'}
          onClick={() => setActiveTab('evolution')}
          className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg text-sm font-medium transition ${
            activeTab === 'evolution'
              ? 'bg-blue-600 text-white'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          <History className="w-4 h-4" /> Evolution ({evolution?.events?.length || 0})
        </button>
      </div>

      {activeTab === 'evolution' ? (
        <EvolutionTimeline
          events={evolution?.events || []}
          hasHistoryBeyondInitial={Boolean(evolution?.has_history_beyond_initial)}
          onCompareVersions={handleComparePair}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Main Content Pane */}
        <div className="lg:col-span-2 space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-6 md:p-8 space-y-6 shadow-sm">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2 flex-wrap mb-2">
                  <Badge variant="primary" size="md">
                    Version {item.version_number || 1}
                  </Badge>
                  {item.is_archived && (
                    <Badge variant="danger" size="md">
                      Archived
                    </Badge>
                  )}
                  {item.superseded_by_id && (
                    <Badge variant="default" size="md">
                      Superseded
                    </Badge>
                  )}
                  {contradictionCount > 0 && (
                    <Link
                      to={`/contradictions?note_id=${item.id}`}
                      className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 transition"
                    >
                      {contradictionCount} possible contradiction{contradictionCount === 1 ? '' : 's'}
                    </Link>
                  )}
                </div>
                <h1 className="text-2xl font-bold text-slate-900">{item.title}</h1>
              </div>
            </div>

            {/* Timestamps & Metadata */}
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500 py-3 border-y border-slate-100">
              <span className="flex items-center gap-1">
                <Clock className="w-4 h-4 text-slate-400" /> Recorded:{' '}
                {new Date(item.created_at).toLocaleString()}
              </span>
              {item.review_date && (
                <span className="flex items-center gap-1 text-amber-700">
                  <Calendar className="w-4 h-4" /> Review Due:{' '}
                  {new Date(item.review_date).toLocaleDateString()}
                </span>
              )}
            </div>

            {/* Body Content */}
            <PageEditor
              key={`${item.id}:${item.version_number || 1}:${draft?.updated_at || ''}`}
              workspaceId={activeWorkspace?.id}
              item={item}
              draft={draft}
              isEditor={isEditor && !item.superseded_by_id && !item.is_archived}
              onVersionSaved={(saved) => {
                setDraft(null);
                setSuccessMsg('New version saved.');
                if (saved?.id && saved.id !== id) {
                  navigate(`/knowledge/${saved.id}`);
                } else {
                  fetchDetail();
                }
              }}
              onReloadLatest={(latest) => {
                setDraft(null);
                if (latest?.id && latest.id !== id) {
                  navigate(`/knowledge/${latest.id}`);
                } else {
                  fetchDetail();
                }
              }}
            />

            {/* Tags & Sources */}
            <div className="space-y-3 pt-6 border-t border-slate-100 text-sm">
              <div>
                <span className="font-semibold text-slate-700 block mb-1">Tags</span>
                <div className="flex flex-wrap items-center gap-1.5">
                  {item.tags && item.tags.length > 0 ? (
                    item.tags.map((t) => (
                      <span
                        key={t}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-100 text-slate-700 text-xs font-medium"
                      >
                        #{t}
                        {isEditor && (
                          <button
                            type="button"
                            onClick={() => handleRemoveTag(t)}
                            disabled={isUpdatingTags}
                            aria-label={`Remove tag ${t}`}
                            className="text-slate-400 hover:text-rose-600 ml-0.5"
                          >
                            ×
                          </button>
                        )}
                      </span>
                    ))
                  ) : (
                    <span className="text-slate-400 text-xs">No tags specified</span>
                  )}
                  {isEditor && (
                    <form onSubmit={handleAddTag} className="inline-flex items-center gap-1 ml-1">
                      <input
                        type="text"
                        value={newTagInput}
                        onChange={(e) => setNewTagInput(e.target.value)}
                        placeholder="Add tag..."
                        aria-label="New tag"
                        className="px-2 py-0.5 text-xs border border-slate-200 rounded-md w-24 focus:outline-none focus:border-blue-500"
                      />
                      <button
                        type="submit"
                        disabled={isUpdatingTags || !newTagInput.trim()}
                        className="px-2 py-0.5 text-xs rounded-md bg-slate-800 text-white hover:bg-slate-900 disabled:opacity-40"
                      >
                        Add
                      </button>
                    </form>
                  )}
                </div>
              </div>

              <div>
                <span className="font-semibold text-slate-700 block mb-1">Source References</span>
                <div className="flex flex-wrap gap-2">
                  {item.source_references && item.source_references.length > 0 ? (
                    item.source_references.map((s, idx) => (
                      <span
                        key={idx}
                        className="inline-flex items-center gap-1 text-xs text-blue-600 bg-blue-50 px-2.5 py-1 rounded border border-blue-100"
                      >
                        <ExternalLink className="w-3 h-3" /> {s}
                      </span>
                    ))
                  ) : (
                    <span className="text-slate-400 text-xs">No source references</span>
                  )}
                </div>
              </div>
            </div>
          </div>

          <AttachmentsPanel
            workspaceId={activeWorkspace?.id}
            rootId={item.root_item_id || item.id}
            isEditor={isEditor}
          />

          <TaskSuggestionPanel
            title="Detected Action-Item Suggestions"
            suggestions={suggestions}
            isEditor={isEditor}
            busyId={busySuggestionId}
            onAccept={handleAcceptSuggestion}
            onReject={handleRejectSuggestion}
          />

          {/* Linked Tasks (FR-097) */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <CheckSquare className="w-4 h-4 text-emerald-600" />
              Linked Tasks ({linkedTasks.length})
            </h2>
            {linkedTasks.length === 0 ? (
              <p className="text-xs text-slate-400">No tasks linked to this note yet.</p>
            ) : (
              <ul className="space-y-2">
                {linkedTasks.map((t) => (
                  <li key={t.id} className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-sm">
                    <Link to={`/tasks/${t.id}`} className="font-medium text-blue-600 hover:underline">
                      {t.title}
                    </Link>
                    <Badge variant={t.status === 'done' ? 'success' : 'default'} size="xs">
                      {t.status}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <LinksPanel
            workspaceId={activeWorkspace?.id}
            entityType="note"
            entityId={item.id}
            rootId={item.root_item_id}
            isEditor={isEditor}
            availableTargets={linkTargets}
          />
        </div>

        {/* Sidebar: Version History & Cutoff Query */}
        <div className="space-y-6">
          {/* Historical Retrieval Card */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Clock className="w-4 h-4 text-blue-600" />
              Historical Retrieval
            </h2>
            <p className="text-xs text-slate-500">
              Query record state at a specific cutoff timestamp to reconstruct past knowledge.
            </p>
            <div className="space-y-2">
              <input
                type="datetime-local"
                value={cutoffTime}
                onChange={(e) => setCutoffTime(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-xs focus:ring-2 focus:ring-blue-500/20"
              />
              <button
                type="button"
                onClick={handleHistoricalRetrieval}
                disabled={!cutoffTime || isCutoffLoading}
                className="w-full py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-xs font-medium transition disabled:opacity-50"
              >
                {isCutoffLoading ? 'Retrieving...' : 'Retrieve as of Cutoff'}
              </button>
            </div>

            {historicalData && (
              <div className="mt-4 p-3 rounded-lg bg-blue-50/50 border border-blue-200 text-xs space-y-1">
                <div className="font-semibold text-blue-900">Historical Snapshot:</div>
                <div>Title: {historicalData.title}</div>
                <div>Version: v{historicalData.version_number}</div>
                <div>Timestamp: {new Date(historicalData.created_at).toLocaleString()}</div>
                <div className="text-slate-600 line-clamp-3 mt-1 italic">"{historicalData.content}"</div>
              </div>
            )}
          </div>

          {/* Chronological Version History */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <History className="w-4 h-4 text-purple-600" />
              Version Timeline ({history.length})
            </h2>
            <div className="space-y-3">
              {history.map((v, index) => {
                const isCurrent = v.id === item.id;
                return (
                  <div
                    key={v.id}
                    className={`p-3 rounded-lg border transition ${
                      isCurrent
                        ? 'border-blue-400 bg-blue-50/30'
                        : 'border-slate-200 bg-slate-50/50 hover:bg-slate-100/70'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-semibold text-xs text-slate-800">
                        Version {v.version_number || index + 1}
                      </span>
                      {isCurrent ? (
                        <span className="text-xs text-blue-600 font-medium">Current</span>
                      ) : (
                        <Link
                          to={`/knowledge/${v.id}`}
                          className="text-xs text-blue-600 hover:underline"
                        >
                          View
                        </Link>
                      )}
                    </div>
                    <div className="text-xs text-slate-500">
                      Recorded: {new Date(v.created_at).toLocaleString()}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
      )}

      {/* Edit Modal (Creates New Version) */}
      <Modal isOpen={isEditOpen} onClose={() => setIsEditOpen(false)} title="Edit Knowledge Item (New Version)" maxWidth="max-w-2xl">
        <form onSubmit={handleUpdate} className="space-y-4">
          <div className="p-3 bg-blue-50 text-blue-800 rounded-lg text-xs leading-relaxed">
            <strong>Immutable Versioning Notice:</strong> Edits never overwrite existing records. Submitting this form creates a new immutable version and preserves previous version history.
          </div>

          {editError && <Alert type="error" message={editError} onClose={() => setEditError(null)} />}

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Title <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Content</label>
            <textarea
              rows={6}
              value={editContent}
              onChange={(e) => setEditContent(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Tags (comma separated)</label>
              <input
                type="text"
                value={editTags}
                onChange={(e) => setEditTags(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Review Date</label>
              <input
                type="date"
                value={editReviewDate}
                onChange={(e) => setEditReviewDate(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Source References</label>
            <input
              type="text"
              value={editSources}
              onChange={(e) => setEditSources(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsEditOpen(false)}
              className="px-4 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isUpdating}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50"
            >
              {isUpdating ? 'Saving New Version...' : 'Save As New Version'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Compare Modal */}
      <Modal isOpen={isCompareOpen} onClose={() => setIsCompareOpen(false)} title="Compare Knowledge Versions" maxWidth="max-w-2xl">
        <div className="space-y-4">
          <p className="text-sm text-slate-600">
            Select another version from history to compare with current version (v{item.version_number}):
          </p>
          <div className="flex gap-2">
            <select
              value={compareTargetId}
              onChange={(e) => setCompareTargetId(e.target.value)}
              className="flex-1 px-3 py-2 rounded-lg border border-slate-200 text-sm"
            >
              <option value="">Select version to compare...</option>
              {history
                .filter((h) => h.id !== item.id)
                .map((h) => (
                  <option key={h.id} value={h.id}>
                    v{h.version_number} — {new Date(h.created_at).toLocaleString()}
                  </option>
                ))}
            </select>
            <button
              type="button"
              onClick={handleCompare}
              disabled={!compareTargetId || isComparing}
              className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition disabled:opacity-50"
            >
              {isComparing ? 'Comparing...' : 'Compare'}
            </button>
          </div>

          {compareResult && (
            <div className="mt-4 p-4 rounded-lg bg-slate-50 border border-slate-200 space-y-3 text-sm">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <h4 className="font-semibold text-slate-800">
                  Comparison: v{compareResult.version_1?.version_number || '?'} vs v{compareResult.version_2?.version_number || '?'}
                </h4>
                <div className="flex items-center gap-2 text-xs">
                  <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                    +{compareResult.lines_added ?? 0} lines
                  </span>
                  <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200">
                    -{compareResult.lines_removed ?? 0} lines
                  </span>
                </div>
              </div>
              {compareResult.title_changed && (
                <div className="p-2.5 bg-white rounded border border-amber-200 font-mono text-xs whitespace-pre-wrap">
                  <div className="font-sans font-semibold text-amber-800 mb-1">Title Diff:</div>
                  {compareResult.title_diff}
                </div>
              )}
              <div className="p-3 bg-white rounded border border-slate-200 font-mono text-xs whitespace-pre-wrap max-h-72 overflow-y-auto">
                {compareResult.content_diff || JSON.stringify(compareResult, null, 2)}
              </div>
            </div>
          )}
        </div>
      </Modal>

      {/* Convert to Task Modal */}
      <Modal isOpen={isConvertOpen} onClose={() => setIsConvertOpen(false)} title="Convert Note to Task">
        <form onSubmit={handleConvertToTask} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Task Title / Selected Text</label>
            <input
              required
              value={convertTitle}
              onChange={(e) => setConvertTitle(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setIsConvertOpen(false)} className="px-4 py-2 text-sm text-slate-600">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 text-sm bg-emerald-600 text-white rounded-lg font-medium">
              Create Linked Task
            </button>
          </div>
        </form>
      </Modal>

      {/* AI Summary Modal (FR-069) */}
      <Modal isOpen={isSummaryOpen} onClose={() => setIsSummaryOpen(false)} title="AI-Generated Summary" maxWidth="max-w-xl">
        {isSummarizing ? (
          <LoadingSpinner text="Generating cited AI summary..." />
        ) : summaryData ? (
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <Badge variant="primary" size="xs">{summaryData.label || 'AI-generated summary'}</Badge>
              {summaryData.validated_sources && (
                <Badge variant="success" size="xs">Validated sources</Badge>
              )}
            </div>
            <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-800 whitespace-pre-wrap">
              {summaryData.summary}
            </div>
            {summaryData.citations?.length > 0 && (
              <div className="space-y-1.5 text-xs">
                <div className="font-semibold text-slate-700">Citations:</div>
                {summaryData.citations.map((c) => (
                  <Link key={c.id} to={`/knowledge/${c.id}`} className="block text-blue-600 hover:underline">
                    {c.title} (v{c.version_number || 1})
                  </Link>
                ))}
              </div>
            )}
          </div>
        ) : null}
      </Modal>
    </div>
  );
}
