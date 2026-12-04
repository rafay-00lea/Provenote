import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ChevronDown,
  ChevronRight,
  Folder,
  FileText,
  Plus,
  Edit2,
  MoveRight,
  Archive,
} from 'lucide-react';
import { notebooksApi } from '../api/notebooks';
import { Modal } from './Modal';
import { Alert } from './Alert';

function flattenPages(groups = []) {
  const out = [];
  function walk(list) {
    for (const p of list) {
      out.push(p);
      if (p.children?.length) walk(p.children);
    }
  }
  for (const g of groups) {
    walk(g.pages || []);
  }
  return out;
}

function PageBranch({
  page,
  depth = 0,
  expanded,
  onToggle,
  isEditor,
  onAddSubpage,
  onOpenRename,
  onOpenMove,
  onArchive,
}) {
  const hasChildren = Boolean(page.children && page.children.length > 0);
  const isExpanded = expanded[page.root_item_id] !== false;

  return (
    <li data-testid="page-tree-node">
      <div
        className="group flex items-center gap-1 py-1 px-1.5 rounded hover:bg-slate-800/70 text-xs text-slate-300"
        style={{ paddingLeft: `${depth * 12 + 4}px` }}
      >
        {hasChildren ? (
          <button
            type="button"
            onClick={() => onToggle(page.root_item_id)}
            aria-label={`Toggle ${page.title}`}
            className="p-0.5 text-slate-400 hover:text-white"
          >
            {isExpanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
          </button>
        ) : (
          <span className="w-4 inline-block shrink-0" />
        )}

        <FileText className="w-3.5 h-3.5 text-blue-400 shrink-0" />
        <Link
          to={`/knowledge/${page.latest_item_id}`}
          className="flex-1 truncate hover:text-white"
          title={page.title}
        >
          {page.title}
        </Link>

        {isEditor && (
          <div className="hidden group-hover:flex items-center gap-0.5 shrink-0">
            <button
              type="button"
              onClick={() => onAddSubpage(page)}
              title="Add subpage"
              aria-label={`Add subpage to ${page.title}`}
              className="p-0.5 text-slate-400 hover:text-white"
            >
              <Plus className="w-3 h-3" />
            </button>
            <button
              type="button"
              onClick={() => onOpenRename(page)}
              title="Rename page"
              aria-label={`Rename ${page.title}`}
              className="p-0.5 text-slate-400 hover:text-white"
            >
              <Edit2 className="w-3 h-3" />
            </button>
            <button
              type="button"
              onClick={() => onOpenMove(page)}
              title="Move to..."
              aria-label={`Move ${page.title}`}
              className="p-0.5 text-slate-400 hover:text-white"
            >
              <MoveRight className="w-3 h-3" />
            </button>
            <button
              type="button"
              onClick={() => onArchive(page)}
              title="Archive page"
              aria-label={`Archive ${page.title}`}
              className="p-0.5 text-slate-400 hover:text-rose-400"
            >
              <Archive className="w-3 h-3" />
            </button>
          </div>
        )}
      </div>

      {hasChildren && isExpanded && (
        <ul>
          {page.children.map((ch) => (
            <PageBranch
              key={ch.root_item_id}
              page={ch}
              depth={depth + 1}
              expanded={expanded}
              onToggle={onToggle}
              isEditor={isEditor}
              onAddSubpage={onAddSubpage}
              onOpenRename={onOpenRename}
              onOpenMove={onOpenMove}
              onArchive={onArchive}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

export function PageTree({ workspaceId, isEditor = false }) {
  const navigate = useNavigate();
  const [groups, setGroups] = useState([]);
  const [expanded, setExpanded] = useState({});
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  // Create Notebook Modal
  const [isNbOpen, setIsNbOpen] = useState(false);
  const [nbName, setNbName] = useState('');

  // Create Page / Subpage Modal
  const [isPageOpen, setIsPageOpen] = useState(false);
  const [pageTitle, setPageTitle] = useState('');
  const [pageNotebookId, setPageNotebookId] = useState('');
  const [pageParentRootId, setPageParentRootId] = useState('');
  const [pageTemplateKey, setPageTemplateKey] = useState('');
  const [templates, setTemplates] = useState([]);
  const [tagFilter, setTagFilter] = useState('');
  const [archivedPages, setArchivedPages] = useState([]);
  const [showArchived, setShowArchived] = useState(false);

  // Rename Modal
  const [renameTarget, setRenameTarget] = useState(null);
  const [renameTitle, setRenameTitle] = useState('');

  // Move Modal
  const [moveTarget, setMoveTarget] = useState(null);
  const [moveNotebookId, setMoveNotebookId] = useState('');
  const [moveParentRootId, setMoveParentRootId] = useState('');

  const reload = useCallback(async (overrideTag = tagFilter) => {
    if (!workspaceId) return;
    try {
      const params = overrideTag?.trim() ? { tag: overrideTag.trim() } : {};
      const data = await notebooksApi.getTree(workspaceId, params);
      setGroups(Array.isArray(data?.notebooks) ? data.notebooks : []);
      setError(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load page tree');
    } finally {
      setIsLoading(false);
    }
  }, [workspaceId, tagFilter]);

  useEffect(() => {
    let active = true;
    async function load() {
      if (!workspaceId) return;
      try {
        const params = tagFilter.trim() ? { tag: tagFilter.trim() } : {};
        const [data, tplData, archData] = await Promise.all([
          notebooksApi.getTree(workspaceId, params),
          notebooksApi.listTemplates?.(workspaceId).catch(() => []) || Promise.resolve([]),
          notebooksApi.listArchivedPages?.(workspaceId).catch(() => []) || Promise.resolve([]),
        ]);
        if (active) {
          setGroups(Array.isArray(data?.notebooks) ? data.notebooks : []);
          if (Array.isArray(tplData)) setTemplates(tplData);
          if (Array.isArray(archData)) setArchivedPages(archData);
          setError(null);
        }
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Failed to load page tree');
      } finally {
        if (active) setIsLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [workspaceId, tagFilter]);

  const toggleKey = (key) => {
    setExpanded((prev) => ({ ...prev, [key]: prev[key] === false }));
  };

  const handleCreateNotebook = async (e) => {
    e.preventDefault();
    if (!nbName.trim()) return;
    try {
      await notebooksApi.createNotebook(workspaceId, { name: nbName.trim() });
      setNbName('');
      setIsNbOpen(false);
      await reload();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create notebook');
    }
  };

  const handleCreatePage = async (e) => {
    e.preventDefault();
    if (!pageTitle.trim()) return;
    try {
      const created = await notebooksApi.createPage(workspaceId, {
        title: pageTitle.trim(),
        notebook_id: pageNotebookId || null,
        parent_root_id: pageParentRootId || null,
        template_key: pageTemplateKey || null,
      });
      setPageTitle('');
      setPageTemplateKey('');
      setIsPageOpen(false);
      await reload();
      if (created?.latest_item_id) {
        navigate(`/knowledge/${created.latest_item_id}`);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create page');
    }
  };

  const handleRename = async (e) => {
    e.preventDefault();
    if (!renameTarget || !renameTitle.trim()) return;
    try {
      await notebooksApi.renamePage(workspaceId, renameTarget.root_item_id, renameTitle.trim());
      setRenameTarget(null);
      await reload();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to rename page');
    }
  };

  const handleMove = async (e) => {
    e.preventDefault();
    if (!moveTarget) return;
    try {
      await notebooksApi.movePage(workspaceId, moveTarget.root_item_id, {
        notebook_id: moveNotebookId || null,
        parent_root_id: moveParentRootId || null,
        position: 0,
      });
      setMoveTarget(null);
      await reload();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to move page');
    }
  };

  const handleArchive = async (page) => {
    try {
      await notebooksApi.archivePage(workspaceId, page.root_item_id);
      await reload();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to archive page');
    }
  };

  if (!workspaceId) return null;

  const realNotebooks = groups.filter((g) => !g.is_unfiled && g.id);
  const allPages = flattenPages(groups);

  return (
    <div className="px-3 py-3 border-t border-slate-800/80 space-y-2" data-testid="sidebar-page-tree">
      <div className="flex items-center justify-between px-1">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Notebooks & Pages
        </span>
        {isEditor && (
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setIsNbOpen(true)}
              aria-label="New notebook"
              title="New notebook"
              className="p-1 rounded text-slate-400 hover:text-white hover:bg-slate-800"
            >
              <Folder className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => {
                setPageNotebookId(realNotebooks[0]?.id || '');
                setPageParentRootId('');
                setIsPageOpen(true);
              }}
              aria-label="New page"
              title="New page"
              className="p-1 rounded text-slate-400 hover:text-white hover:bg-slate-800"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      <input
        type="text"
        aria-label="Filter pages by tag"
        value={tagFilter}
        onChange={(e) => setTagFilter(e.target.value)}
        placeholder="Filter by tag..."
        className="w-full px-2 py-1 rounded bg-slate-800/70 border border-slate-700 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
      />

      {isLoading ? (
        <p className="text-xs text-slate-500 px-1">Loading tree...</p>
      ) : groups.length === 0 ? (
        <p className="text-xs text-slate-500 px-1">No notebooks or pages yet.</p>
      ) : (
        <div className="space-y-1 max-h-64 overflow-y-auto pr-1">
          {groups.map((grp) => {
            const gKey = grp.id || 'unfiled';
            const isOpen = expanded[gKey] !== false;
            return (
              <div key={gKey} className="space-y-0.5">
                <div className="flex items-center justify-between px-1 py-1 rounded hover:bg-slate-800/60 text-xs text-slate-200 font-medium">
                  <button
                    type="button"
                    onClick={() => toggleKey(gKey)}
                    className="flex items-center gap-1.5 flex-1 text-left truncate"
                  >
                    {isOpen ? (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    )}
                    <Folder className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                    <span className="truncate">{grp.name}</span>
                  </button>
                  {isEditor && !grp.is_unfiled && grp.id && (
                    <button
                      type="button"
                      onClick={() => {
                        setPageNotebookId(grp.id);
                        setPageParentRootId('');
                        setIsPageOpen(true);
                      }}
                      title={`Add page in ${grp.name}`}
                      className="p-0.5 text-slate-400 hover:text-white"
                    >
                      <Plus className="w-3 h-3" />
                    </button>
                  )}
                </div>

                {isOpen && (
                  <ul className="space-y-0.5">
                    {(grp.pages || []).map((p) => (
                      <PageBranch
                        key={p.root_item_id}
                        page={p}
                        depth={0}
                        expanded={expanded}
                        onToggle={toggleKey}
                        isEditor={isEditor}
                        onAddSubpage={(parent) => {
                          setPageNotebookId(parent.notebook_id || '');
                          setPageParentRootId(parent.root_item_id);
                          setIsPageOpen(true);
                        }}
                        onOpenRename={(target) => {
                          setRenameTarget(target);
                          setRenameTitle(target.title);
                        }}
                        onOpenMove={(target) => {
                          setMoveTarget(target);
                          setMoveNotebookId(target.notebook_id || '');
                          setMoveParentRootId(target.parent_root_id || '');
                        }}
                        onArchive={handleArchive}
                      />
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      )}

      {archivedPages.length > 0 && (
        <div className="pt-2 border-t border-slate-800/70">
          <button
            type="button"
            onClick={() => setShowArchived((v) => !v)}
            className="w-full flex items-center justify-between px-1 py-1 text-[11px] font-medium text-slate-400 hover:text-slate-200"
          >
            <span>Archived Pages ({archivedPages.length})</span>
            {showArchived ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
          </button>
          {showArchived && (
            <ul className="space-y-1 mt-1">
              {archivedPages.map((ap) => (
                <li
                  key={ap.root_item_id}
                  className="flex items-center justify-between gap-1 px-1.5 py-1 rounded bg-slate-800/40 text-xs text-slate-400"
                >
                  <span className="truncate">{ap.title}</span>
                  {isEditor && (
                    <button
                      type="button"
                      onClick={async () => {
                        await notebooksApi.restorePage(workspaceId, ap.root_item_id);
                        setArchivedPages((prev) =>
                          prev.filter((x) => x.root_item_id !== ap.root_item_id)
                        );
                        await reload();
                      }}
                      className="text-[11px] text-blue-400 hover:text-blue-300 shrink-0"
                    >
                      Restore page
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Create Notebook Modal */}
      <Modal isOpen={isNbOpen} onClose={() => setIsNbOpen(false)} title="Create Notebook">
        <form onSubmit={handleCreateNotebook} className="space-y-4">
          <input
            required
            aria-label="Notebook name"
            value={nbName}
            onChange={(e) => setNbName(e.target.value)}
            placeholder="e.g. Architecture"
            className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setIsNbOpen(false)} className="px-3 py-1.5 text-sm text-slate-600">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm bg-blue-600 text-white rounded-lg font-medium">
              Create
            </button>
          </div>
        </form>
      </Modal>

      {/* Create Page Modal */}
      <Modal isOpen={isPageOpen} onClose={() => setIsPageOpen(false)} title="Create Page">
        <form onSubmit={handleCreatePage} className="space-y-4">
          <input
            required
            aria-label="Page title"
            value={pageTitle}
            onChange={(e) => setPageTitle(e.target.value)}
            placeholder="Page title..."
            className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900"
          />
          {templates.length > 0 && (
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                Template (optional)
              </label>
              <select
                aria-label="Page template"
                value={pageTemplateKey}
                onChange={(e) => setPageTemplateKey(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
              >
                <option value="">Blank page</option>
                {templates.map((tpl) => (
                  <option key={tpl.key} value={tpl.key}>
                    {tpl.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setIsPageOpen(false)} className="px-3 py-1.5 text-sm text-slate-600">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm bg-blue-600 text-white rounded-lg font-medium">
              Create Page
            </button>
          </div>
        </form>
      </Modal>

      {/* Rename Modal */}
      <Modal isOpen={Boolean(renameTarget)} onClose={() => setRenameTarget(null)} title="Rename Page">
        <form onSubmit={handleRename} className="space-y-4">
          <input
            required
            aria-label="New page title"
            value={renameTitle}
            onChange={(e) => setRenameTitle(e.target.value)}
            className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setRenameTarget(null)} className="px-3 py-1.5 text-sm text-slate-600">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm bg-blue-600 text-white rounded-lg font-medium">
              Save Name
            </button>
          </div>
        </form>
      </Modal>

      {/* Move To Modal */}
      <Modal isOpen={Boolean(moveTarget)} onClose={() => setMoveTarget(null)} title="Move Page To...">
        <form onSubmit={handleMove} className="space-y-4 text-slate-900">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Notebook</label>
            <select
              aria-label="Destination notebook"
              value={moveNotebookId}
              onChange={(e) => setMoveNotebookId(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            >
              <option value="">(Unfiled)</option>
              {realNotebooks.map((nb) => (
                <option key={nb.id} value={nb.id}>
                  {nb.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Parent Page (Optional)</label>
            <select
              aria-label="Destination parent page"
              value={moveParentRootId}
              onChange={(e) => setMoveParentRootId(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            >
              <option value="">(Top level)</option>
              {allPages
                .filter((p) => p.root_item_id !== moveTarget?.root_item_id)
                .map((p) => (
                  <option key={p.root_item_id} value={p.root_item_id}>
                    {p.title}
                  </option>
                ))}
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setMoveTarget(null)} className="px-3 py-1.5 text-sm text-slate-600">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm bg-blue-600 text-white rounded-lg font-medium">
              Move Page
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
