import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Network, Filter } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { graphApi } from '../api/graph';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';

const NODE_COLORS = {
  note: '#2563eb',
  version: '#0284c7',
  decision: '#7c3aed',
  task: '#059669',
  project: '#d97706',
  restricted: '#64748b',
};

function computeCircularLayout(nodes, width = 820, height = 520) {
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) * 0.36;
  const positions = {};
  const count = nodes.length || 1;
  nodes.forEach((n, idx) => {
    const angle = (2 * Math.PI * idx) / count - Math.PI / 2;
    positions[n.key] = {
      x: cx + (count === 1 ? 0 : radius * Math.cos(angle)),
      y: cy + (count === 1 ? 0 : radius * Math.sin(angle)),
    };
  });
  return positions;
}

export function GraphPage() {
  const { activeWorkspace } = useWorkspace();
  const navigate = useNavigate();

  const [graph, setGraph] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  const [typeFilter, setTypeFilter] = useState('');
  const [tagFilter, setTagFilter] = useState('');
  const [limit, setLimit] = useState(100);

  useEffect(() => {
    let active = true;
    async function load() {
      if (!activeWorkspace) return;
      try {
        const params = { limit };
        if (typeFilter) params.types = typeFilter;
        if (tagFilter.trim()) params.tag = tagFilter.trim();
        const data = await graphApi.getGraph(activeWorkspace.id, params);
        if (active) {
          setGraph(data);
          setError(null);
        }
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Failed to load knowledge graph');
      } finally {
        if (active) setIsLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [activeWorkspace, typeFilter, tagFilter, limit]);

  const handleNodeClick = (node) => {
    if (node.restricted || !node.entity_id) return;
    if (node.entity_type === 'note' || node.entity_type === 'version') {
      navigate(`/knowledge/${node.entity_id}`);
    } else if (node.entity_type === 'decision') {
      navigate(`/decisions/${node.entity_id}`);
    } else if (node.entity_type === 'task') {
      navigate(`/tasks/${node.entity_id}`);
    } else if (node.entity_type === 'project') {
      navigate(`/projects/${node.entity_id}`);
    }
  };

  const nodes = graph?.nodes || [];
  const edges = graph?.edges || [];
  const positions = computeCircularLayout(nodes);

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <Network className="w-6 h-6 text-indigo-600" />
            Knowledge Graph
          </h1>
          <p className="text-sm text-slate-500">
            Interactive map of notes, decisions, tasks, projects, and typed links (up to {limit} nodes).
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center gap-3 shadow-xs">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-600">
          <Filter className="w-4 h-4" /> Filters:
        </div>
        <select
          aria-label="Filter by type"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs bg-white"
        >
          <option value="">All types</option>
          <option value="note">Notes</option>
          <option value="decision">Decisions</option>
          <option value="task">Tasks</option>
          <option value="project">Projects</option>
          <option value="supports">Edge: supports</option>
          <option value="contradicts">Edge: contradicts</option>
          <option value="supersedes">Edge: supersedes</option>
          <option value="derived-from">Edge: derived-from</option>
          <option value="depends-on">Edge: depends-on</option>
          <option value="relates-to">Edge: relates-to</option>
        </select>
        <input
          type="text"
          value={tagFilter}
          onChange={(e) => setTagFilter(e.target.value)}
          placeholder="Filter by tag..."
          className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs"
        />
        <label className="flex items-center gap-1.5 text-xs text-slate-600">
          Node limit:
          <input
            type="number"
            min={1}
            max={200}
            value={limit}
            onChange={(e) => setLimit(Math.max(1, Math.min(200, Number(e.target.value) || 100)))}
            className="w-16 px-2 py-1 rounded border border-slate-200 text-xs"
          />
        </label>
        {graph && (
          <span className="ml-auto text-xs text-slate-500">
            Showing {graph.total_nodes} node(s), {graph.total_edges} edge(s)
            {graph.truncated ? ' (capped by limit)' : ''}
          </span>
        )}
      </div>

      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      {isLoading ? (
        <LoadingSpinner text="Building knowledge graph..." />
      ) : nodes.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          No graph nodes match the selected filters.
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
          <div className="flex flex-wrap gap-3 text-xs text-slate-600 px-2">
            {Object.entries(NODE_COLORS).map(([k, color]) => (
              <span key={k} className="inline-flex items-center gap-1.5 capitalize">
                <span className="w-3 h-3 rounded-full inline-block" style={{ backgroundColor: color }} />
                {k}
              </span>
            ))}
          </div>

          <svg
            viewBox="0 0 820 520"
            className="w-full h-[520px] bg-slate-50/70 rounded-lg border border-slate-100"
            role="img"
            aria-label="Knowledge graph visualization"
          >
            <defs>
              <marker
                id="arrow"
                viewBox="0 0 10 10"
                refX="22"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
              </marker>
            </defs>

            {edges.map((edge) => {
              const p1 = positions[edge.source];
              const p2 = positions[edge.target];
              if (!p1 || !p2) return null;
              const mx = (p1.x + p2.x) / 2;
              const my = (p1.y + p2.y) / 2;
              return (
                <g key={edge.id}>
                  <line
                    x1={p1.x}
                    y1={p1.y}
                    x2={p2.x}
                    y2={p2.y}
                    stroke="#94a3b8"
                    strokeWidth="1.5"
                    markerEnd="url(#arrow)"
                  />
                  <text
                    x={mx}
                    y={my - 4}
                    textAnchor="middle"
                    className="fill-slate-500 text-[10px]"
                  >
                    {edge.type}
                  </text>
                </g>
              );
            })}

            {nodes.map((node) => {
              const pos = positions[node.key];
              if (!pos) return null;
              const fill = node.restricted
                ? NODE_COLORS.restricted
                : NODE_COLORS[node.entity_type] || '#475569';
              const shortTitle =
                node.title.length > 22 ? `${node.title.slice(0, 20)}…` : node.title;
              return (
                <g
                  key={node.key}
                  transform={`translate(${pos.x}, ${pos.y})`}
                  onClick={() => handleNodeClick(node)}
                  className={node.restricted ? 'cursor-not-allowed' : 'cursor-pointer'}
                >
                  <circle
                    r="18"
                    fill={fill}
                    stroke="#ffffff"
                    strokeWidth="2.5"
                    strokeDasharray={node.restricted ? '4 2' : undefined}
                  />
                  <text
                    y="32"
                    textAnchor="middle"
                    className="fill-slate-800 text-[11px] font-medium"
                  >
                    {shortTitle}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </div>
  );
}
