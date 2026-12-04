import { useState, useEffect } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  BookOpen,
  GitBranch,
  Bot,
  AlertTriangle,
  FolderGit2,
  CheckSquare,
  FolderKanban,
  GitCompareArrows,
  HelpCircle,
  LogOut,
  ChevronDown,
  Menu,
  X,
  Shield,
  Network,
  Search,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { tasksApi } from '../api/tasks';
import { contradictionsApi } from '../api/contradictions';
import { gapsApi } from '../api/gaps';
import { RoleBadge } from './Badge';
import { PageTree } from './PageTree';

export function Layout() {
  const { user, logout } = useAuth();
  const {
    workspaces,
    activeWorkspace,
    switchWorkspace,
    currentRole,
    isViewer,
    isEditor,
  } = useWorkspace();
  const [isWorkspaceDropdownOpen, setIsWorkspaceDropdownOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState('');
  const [dueSoonCount, setDueSoonCount] = useState(0);
  const [contradictionCount, setContradictionCount] = useState(0);
  const [openGapCount, setOpenGapCount] = useState(0);
  const navigate = useNavigate();

  useEffect(() => {
    if (!activeWorkspace) {
      setDueSoonCount(0);
      setContradictionCount(0);
      setOpenGapCount(0);
      return;
    }
    let cancelled = false;
    tasksApi
      .getReminders(activeWorkspace.id, 3)
      .then((res) => {
        if (!cancelled) setDueSoonCount(Array.isArray(res) ? res.length : 0);
      })
      .catch(() => {
        if (!cancelled) setDueSoonCount(0);
      });
    contradictionsApi
      .list(activeWorkspace.id, { status: 'suggested' })
      .then((res) => {
        if (!cancelled) setContradictionCount(Array.isArray(res) ? res.length : 0);
      })
      .catch(() => {
        if (!cancelled) setContradictionCount(0);
      });
    gapsApi
      .list(activeWorkspace.id, { status: 'open' })
      .then((res) => {
        if (!cancelled) setOpenGapCount(Array.isArray(res) ? res.length : 0);
      })
      .catch(() => {
        if (!cancelled) setOpenGapCount(0);
      });
    return () => {
      cancelled = true;
    };
  }, [activeWorkspace]);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const navItems = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/search', label: 'Search', icon: Search },
    { to: '/knowledge', label: 'Knowledge Base', icon: BookOpen },
    { to: '/decisions', label: 'Decision Records', icon: GitBranch },
    { to: '/tasks', label: 'Tasks', icon: CheckSquare, badge: dueSoonCount > 0 ? `${dueSoonCount} Due soon` : null },
    { to: '/projects', label: 'Projects', icon: FolderKanban },
    {
      to: '/contradictions',
      label: 'Contradictions',
      icon: GitCompareArrows,
      badge: contradictionCount > 0 ? String(contradictionCount) : null,
    },
    {
      to: '/gaps',
      label: 'Knowledge Gaps',
      icon: HelpCircle,
      badge: openGapCount > 0 ? String(openGapCount) : null,
    },
    { to: '/graph', label: 'Knowledge Graph', icon: Network },
    { to: '/ai', label: 'AI Assistant', icon: Bot },
    { to: '/reviews', label: 'Staleness & Conflicts', icon: AlertTriangle },
    { to: '/workspaces', label: 'Workspaces', icon: FolderGit2 },
  ];

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-slate-50 text-slate-800">
      {/* Mobile Header */}
      <header className="md:hidden flex items-center justify-between p-4 bg-slate-900 text-white border-b border-slate-800">
        <div className="flex items-center gap-2 font-bold text-lg">
          <BookOpen className="w-5 h-5 text-blue-400" />
          <span>DecisionKnowledge</span>
        </div>
        <button
          type="button"
          onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
          className="p-1 rounded text-slate-300 hover:text-white"
          aria-label="Toggle mobile menu"
        >
          {isMobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
        </button>
      </header>

      {/* Sidebar Navigation */}
      <aside
        className={`${
          isMobileMenuOpen ? 'flex' : 'hidden'
        } md:flex flex-col w-full md:w-64 bg-slate-900 text-slate-300 border-r border-slate-800 shrink-0 select-none z-30`}
      >
        <div className="hidden md:flex items-center gap-2.5 px-6 py-5 border-b border-slate-800/80">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white font-bold shadow-md shadow-blue-500/20">
            DK
          </div>
          <div>
            <div className="font-bold text-white leading-tight">Decision Knowledge</div>
            <div className="text-[11px] text-slate-400 font-medium">Temporal MVP</div>
          </div>
        </div>

        {/* Workspace Selector Dropdown in Sidebar */}
        <div className="p-4 border-b border-slate-800/60 relative space-y-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const q = globalSearch.trim();
              navigate(q ? `/search?q=${encodeURIComponent(q)}` : '/search');
            }}
            className="relative"
          >
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              aria-label="Global workspace search"
              value={globalSearch}
              onChange={(e) => setGlobalSearch(e.target.value)}
              placeholder="Search workspace..."
              className="w-full pl-8 pr-2.5 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-xs text-white placeholder-slate-400 focus:outline-none focus:border-blue-500"
            />
          </form>
          <div>
          <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1.5">
            Active Workspace
          </label>
          <button
            type="button"
            onClick={() => setIsWorkspaceDropdownOpen(!isWorkspaceDropdownOpen)}
            className="w-full flex items-center justify-between p-2 rounded-lg bg-slate-800 hover:bg-slate-750 border border-slate-700 text-left transition text-sm text-white"
          >
            <div className="truncate pr-2">
              <div className="font-medium truncate">{activeWorkspace?.name || 'No Workspace'}</div>
              <div className="text-xs text-slate-400 flex items-center gap-1.5 mt-0.5">
                <span className="capitalize">{activeWorkspace?.type || 'personal'}</span>
                <span>•</span>
                <span className="capitalize text-blue-300">{currentRole}</span>
              </div>
            </div>
            <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
          </button>
          </div>

          {isWorkspaceDropdownOpen && (
            <div className="absolute left-4 right-4 top-full mt-1 bg-slate-800 border border-slate-700 rounded-lg shadow-xl z-50 py-1.5 overflow-hidden">
              <div className="px-3 py-1.5 text-xs text-slate-400 font-medium border-b border-slate-700/50">
                Switch Workspace
              </div>
              <div className="max-h-56 overflow-y-auto">
                {workspaces.map((ws) => (
                  <button
                    key={ws.id}
                    type="button"
                    onClick={() => {
                      switchWorkspace(ws);
                      setIsWorkspaceDropdownOpen(false);
                    }}
                    className={`w-full text-left px-3 py-2 text-sm flex items-center justify-between hover:bg-slate-700/70 transition ${
                      ws.id === activeWorkspace?.id ? 'bg-blue-600/20 text-blue-400 font-medium' : 'text-slate-200'
                    }`}
                  >
                    <span className="truncate">{ws.name}</span>
                    <span className="text-[11px] uppercase tracking-wide opacity-70 ml-2">{ws.type}</span>
                  </button>
                ))}
              </div>
              <div className="border-t border-slate-700/50 pt-1">
                <NavLink
                  to="/workspaces"
                  onClick={() => setIsWorkspaceDropdownOpen(false)}
                  className="block px-3 py-1.5 text-xs text-blue-400 hover:text-blue-300 hover:bg-slate-700/40"
                >
                  + Manage / Create Workspace
                </NavLink>
              </div>
            </div>
          )}
        </div>

        {/* Navigation Items */}
        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setIsMobileMenuOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition ${
                    isActive
                      ? 'bg-blue-600 text-white shadow-sm'
                      : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60'
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="flex-1">{item.label}</span>
                {item.badge && (
                  <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded-full bg-amber-500 text-slate-950">
                    {item.badge}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <PageTree workspaceId={activeWorkspace?.id} isEditor={isEditor} />

        {/* User Profile & Logout */}
        <div className="p-4 border-t border-slate-800/80 bg-slate-950/40 flex items-center justify-between">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-8 h-8 rounded-full bg-slate-700 text-white flex items-center justify-center text-xs font-semibold shrink-0">
              {user?.full_name?.charAt(0) || user?.email?.charAt(0) || 'U'}
            </div>
            <div className="overflow-hidden">
              <div className="text-sm font-medium text-white truncate">{user?.full_name}</div>
              <div className="text-xs text-slate-400 truncate">{user?.email}</div>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800 transition"
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        {/* Permission Notification Banner for Viewers */}
        {activeWorkspace && !isEditor && (
          <div className="bg-amber-500/10 border-b border-amber-500/20 px-6 py-2 text-xs text-amber-800 flex items-center gap-2">
            <Shield className="w-4 h-4 text-amber-600 shrink-0" />
            <span>
              <strong>Viewer access:</strong> You have read-only permissions in workspace "{activeWorkspace.name}".
              Creating, editing, and review actions are restricted to editors and owners.
            </span>
          </div>
        )}

        <div className="flex-1 p-6 md:p-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
