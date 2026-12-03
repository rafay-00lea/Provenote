import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { Link2, Plus, Trash2, ArrowDownLeft, ArrowUpRight, Zap, Lock } from 'lucide-react';
import { graphApi } from '../api/graph';
import { Badge } from './Badge';
import { Modal } from './Modal';
import { Alert } from './Alert';

const RELATIONSHIP_TYPES = [
  'supports',
  'contradicts',
  'supersedes',
  'derived-from',
  'depends-on',
  'relates-to',
];

function getEntityPath(entityType, entityId) {
  if (!entityId) return null;
  if (entityType === 'note' || entityType === 'version') return `/knowledge/${entityId}`;
  if (entityType === 'decision') return `/decisions/${entityId}`;
  if (entityType === 'task') return `/tasks/${entityId}`;
  if (entityType === 'project') return `/projects/${entityId}`;
  return null;
}

export function LinksPanel({
  workspaceId,
  entityType,
  entityId,
  rootId = null,
  isEditor = false,
  availableTargets = [],
}) {
  const canonicalEntityId = rootId || entityId;
  const [links, setLinks] = useState([]);
  const [backlinks, setBacklinks] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  // Add link form
  const [relType, setRelType] = useState('relates-to');
  const [selectedTarget, setSelectedTarget] = useState('');
  const [isSaving, setIsSaving] = useState(false);

  // Impact modal
  const [isImpactOpen, setIsImpactOpen] = useState(false);
  const [impactData, setImpactData] = useState(null);
  const [isImpactLoading, setIsImpactLoading] = useState(false);

  const reload = useCallback(async () => {
    if (!workspaceId || !canonicalEntityId) return;
    try {
      const [linksRes, backlinksRes] = await Promise.all([
        graphApi.listLinks(workspaceId, { entity: canonicalEntityId }),
        entityType === 'note'
          ? graphApi.getNoteBacklinks(workspaceId, canonicalEntityId).catch(() => [])
          : Promise.resolve([]),
      ]);
      setLinks(Array.isArray(linksRes) ? linksRes : []);
      setBacklinks(Array.isArray(backlinksRes) ? backlinksRes : []);
      setError(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load links');
    } finally {
      setIsLoading(false);
    }
  }, [workspaceId, canonicalEntityId, entityType]);

  useEffect(() => {
    let active = true;
    async function init() {
      if (!workspaceId || !canonicalEntityId) return;
      try {
        const [linksRes, backlinksRes] = await Promise.all([
          graphApi.listLinks(workspaceId, { entity: canonicalEntityId }),
          entityType === 'note'
            ? graphApi.getNoteBacklinks(workspaceId, canonicalEntityId).catch(() => [])
            : Promise.resolve([]),
        ]);
        if (!active) return;
        setLinks(Array.isArray(linksRes) ? linksRes : []);
        setBacklinks(Array.isArray(backlinksRes) ? backlinksRes : []);
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Failed to load links');
      } finally {
        if (active) setIsLoading(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [workspaceId, canonicalEntityId, entityType]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!selectedTarget) return;
    const [toType, toId] = selectedTarget.split(':');
    if (!toType || !toId) return;
    setIsSaving(true);
    setError(null);
    try {
      await graphApi.createLink(workspaceId, {
        from_type: entityType,
        from_id: canonicalEntityId,
        to_type: toType,
        to_id: toId,
        type: relType,
      });
      setSelectedTarget('');
      await reload();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create link');
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async (linkId) => {
    if (!linkId) return;
    setError(null);
    try {
      await graphApi.deleteLink(workspaceId, linkId);
      await reload();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to delete link');
    }
  };

  const handleOpenImpact = async () => {
    setIsImpactOpen(true);
    setIsImpactLoading(true);
    setImpactData(null);
    try {
      const res = await graphApi.getImpact(workspaceId, entityType, canonicalEntityId);
      setImpactData(res);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to compute impact');
    } finally {
      setIsImpactLoading(false);
    }
  };

  const outgoing = links.filter(
    (l) => l.from_id === canonicalEntityId || (entityId && l.from_id === entityId)
  );
  const incoming =
    entityType === 'note'
      ? backlinks
      : links.filter((l) => l.to_id === canonicalEntityId || (entityId && l.to_id === entityId));

  const targetChoices = availableTargets.filter(
    (t) => t.id !== canonicalEntityId && t.id !== entityId
  );

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4" data-testid="links-panel">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
          <Link2 className="w-4 h-4 text-indigo-600" />
          Typed Links & Backlinks ({links.length})
        </h2>
        <button
          type="button"
          onClick={handleOpenImpact}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800 text-xs font-semibold transition"
        >
          <Zap className="w-3.5 h-3.5" /> Impact
        </button>
      </div>

      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {isEditor && (
        <form onSubmit={handleCreate} className="flex flex-col sm:flex-row gap-2">
          <select
            aria-label="Relationship type"
            value={relType}
            onChange={(e) => setRelType(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs bg-white"
          >
            {RELATIONSHIP_TYPES.map((rt) => (
              <option key={rt} value={rt}>
                {rt}
              </option>
            ))}
          </select>
          <select
            aria-label="Target record"
            value={selectedTarget}
            onChange={(e) => setSelectedTarget(e.target.value)}
            className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs bg-white"
          >
            <option value="">Select target record...</option>
            {targetChoices.map((t) => (
              <option key={`${t.type}:${t.id}`} value={`${t.type}:${t.id}`}>
                [{t.type}] {t.title}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={!selectedTarget || isSaving}
            className="inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium transition disabled:opacity-50"
          >
            <Plus className="w-3.5 h-3.5" /> {isSaving ? 'Adding...' : 'Add Link'}
          </button>
        </form>
      )}

      {isLoading ? (
        <p className="text-xs text-slate-400">Loading links...</p>
      ) : (
        <div className="space-y-3">
          <div>
            <div className="text-xs font-semibold text-slate-600 flex items-center gap-1 mb-1.5">
              <ArrowUpRight className="w-3.5 h-3.5 text-slate-400" /> Outgoing ({outgoing.length})
            </div>
            {outgoing.length === 0 ? (
              <p className="text-xs text-slate-400">No outgoing links.</p>
            ) : (
              <ul className="space-y-1.5">
                {outgoing.map((lnk, idx) => {
                  const href = !lnk.to_restricted ? getEntityPath(lnk.to_type, lnk.to_id) : null;
                  return (
                    <li
                      key={lnk.id || `out-${idx}`}
                      className="flex items-center justify-between gap-2 p-2 rounded-lg bg-slate-50 border border-slate-100 text-xs"
                    >
                      <div className="flex items-center gap-2 flex-wrap">
                        <Badge variant="primary" size="xs">
                          {lnk.type}
                        </Badge>
                        {lnk.to_restricted ? (
                          <span className="inline-flex items-center gap-1 text-slate-500">
                            <Lock className="w-3 h-3" /> {lnk.to_title || 'Restricted record'}
                          </span>
                        ) : href ? (
                          <Link to={href} className="font-medium text-blue-600 hover:underline">
                            [{lnk.to_type}] {lnk.to_title}
                          </Link>
                        ) : (
                          <span className="font-medium text-slate-700">
                            [{lnk.to_type}] {lnk.to_title}
                          </span>
                        )}
                        <span className="text-[10px] text-slate-400">({lnk.origin})</span>
                      </div>
                      {isEditor && !lnk.readonly && lnk.id && (
                        <button
                          type="button"
                          onClick={() => handleDelete(lnk.id)}
                          className="p-1 text-slate-400 hover:text-rose-600"
                          title="Remove link"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div>
            <div className="text-xs font-semibold text-slate-600 flex items-center gap-1 mb-1.5">
              <ArrowDownLeft className="w-3.5 h-3.5 text-slate-400" /> Backlinks ({incoming.length})
            </div>
            {incoming.length === 0 ? (
              <p className="text-xs text-slate-400">No backlinks yet.</p>
            ) : (
              <ul className="space-y-1.5">
                {incoming.map((lnk, idx) => {
                  const href = !lnk.from_restricted ? getEntityPath(lnk.from_type, lnk.from_id) : null;
                  return (
                    <li
                      key={lnk.id || `in-${idx}`}
                      className="flex items-center justify-between gap-2 p-2 rounded-lg bg-slate-50 border border-slate-100 text-xs"
                    >
                      <div className="flex items-center gap-2 flex-wrap">
                        <Badge variant="default" size="xs">
                          {lnk.type}
                        </Badge>
                        {lnk.from_restricted ? (
                          <span className="inline-flex items-center gap-1 text-slate-500">
                            <Lock className="w-3 h-3" /> {lnk.from_title || 'Restricted record'}
                          </span>
                        ) : href ? (
                          <Link to={href} className="font-medium text-blue-600 hover:underline">
                            [{lnk.from_type}] {lnk.from_title}
                          </Link>
                        ) : (
                          <span className="font-medium text-slate-700">
                            [{lnk.from_type}] {lnk.from_title}
                          </span>
                        )}
                        <span className="text-[10px] text-slate-400">({lnk.origin})</span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>
      )}

      <Modal isOpen={isImpactOpen} onClose={() => setIsImpactOpen(false)} title="Impact Analysis" maxWidth="max-w-xl">
        {isImpactLoading ? (
          <p className="text-sm text-slate-500 py-4">Analyzing directly linked records...</p>
        ) : !impactData || impactData.affected.length === 0 ? (
          <p className="text-sm text-slate-500 py-4">No directly linked records affected.</p>
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-slate-600">
              {impactData.total_affected} directly linked record(s) affected by changes to{' '}
              <strong>{impactData.subject_title}</strong>:
            </p>
            <ul className="space-y-2 max-h-80 overflow-y-auto">
              {impactData.affected.map((item, idx) => {
                const href = !item.restricted ? getEntityPath(item.entity_type, item.entity_id) : null;
                return (
                  <li
                    key={`${item.entity_type}-${item.entity_id || idx}-${item.relationship_type}`}
                    className="p-3 rounded-lg border border-slate-200 bg-slate-50 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      {item.restricted ? (
                        <span className="font-semibold text-slate-600 inline-flex items-center gap-1">
                          <Lock className="w-3 h-3" /> {item.title}
                        </span>
                      ) : href ? (
                        <Link to={href} className="font-semibold text-blue-600 hover:underline">
                          [{item.entity_type}] {item.title}
                        </Link>
                      ) : (
                        <span className="font-semibold text-slate-800">{item.title}</span>
                      )}
                      <Badge variant="warning" size="xs">
                        {item.relationship_type}
                      </Badge>
                    </div>
                    <div className="text-slate-600 font-mono text-[11px]">{item.relationship_path}</div>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </Modal>
    </div>
  );
}
