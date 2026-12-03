import { useState, useEffect } from 'react';
import {
  FolderGit2,
  Plus,
  Users,
  Shield,
  UserPlus,
  Trash2,
  Check,
  Building,
  User,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { workspaceApi } from '../api/workspaces';
import { Modal } from '../components/Modal';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { RoleBadge, Badge } from '../components/Badge';

export function WorkspacesPage() {
  const { user } = useAuth();
  const {
    workspaces,
    activeWorkspace,
    switchWorkspace,
    refreshWorkspaces,
    currentRole,
    isOwner,
  } = useWorkspace();

  const [activeTabWorkspace, setActiveTabWorkspace] = useState(null);
  const [detailedWorkspace, setDetailedWorkspace] = useState(null);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Create Workspace Modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [teamName, setTeamName] = useState('');
  const [teamDesc, setTeamDesc] = useState('');
  const [isCreating, setIsCreating] = useState(false);

  // Add Member Modal
  const [isAddMemberOpen, setIsAddMemberOpen] = useState(false);
  const [memberEmail, setMemberEmail] = useState('');
  const [memberRole, setMemberRole] = useState('editor');
  const [isAddingMember, setIsAddingMember] = useState(false);

  useEffect(() => {
    if (activeWorkspace) {
      setActiveTabWorkspace(activeWorkspace);
    } else if (workspaces.length > 0) {
      setActiveTabWorkspace(workspaces[0]);
    }
  }, [activeWorkspace, workspaces]);

  useEffect(() => {
    async function loadWorkspaceDetail() {
      if (!activeTabWorkspace) return;
      setIsLoadingDetail(true);
      setError(null);
      try {
        const data = await workspaceApi.get(activeTabWorkspace.id);
        setDetailedWorkspace(data);
      } catch (err) {
        console.error('Failed to load workspace details:', err);
        setError(err.response?.data?.detail || 'Failed to load workspace details');
      } finally {
        setIsLoadingDetail(false);
      }
    }
    loadWorkspaceDetail();
  }, [activeTabWorkspace]);

  const handleCreateWorkspace = async (e) => {
    e.preventDefault();
    if (!teamName.trim()) return;
    setIsCreating(true);
    setError(null);

    try {
      const created = await workspaceApi.create({
        name: teamName.trim(),
        description: teamDesc.trim() || undefined,
        workspace_type: 'team',
      });
      setSuccessMsg(`Team workspace "${created.name}" created!`);
      setIsCreateOpen(false);
      setTeamName('');
      setTeamDesc('');
      await refreshWorkspaces();
      switchWorkspace(created.id);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create workspace');
    } finally {
      setIsCreating(false);
    }
  };

  const handleAddMember = async (e) => {
    e.preventDefault();
    if (!memberEmail.trim() || !detailedWorkspace) return;
    setIsAddingMember(true);
    setError(null);

    try {
      await workspaceApi.addMember(detailedWorkspace.id, {
        email: memberEmail.trim(),
        role: memberRole,
      });
      setSuccessMsg(`Added ${memberEmail} as ${memberRole}`);
      setIsAddMemberOpen(false);
      setMemberEmail('');
      setMemberRole('editor');
      // Reload workspace details
      const refreshed = await workspaceApi.get(detailedWorkspace.id);
      setDetailedWorkspace(refreshed);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to add member');
    } finally {
      setIsAddingMember(false);
    }
  };

  const handleUpdateRole = async (userId, newRole) => {
    if (!detailedWorkspace) return;
    try {
      await workspaceApi.updateMember(detailedWorkspace.id, userId, newRole);
      setSuccessMsg('Member role updated');
      const refreshed = await workspaceApi.get(detailedWorkspace.id);
      setDetailedWorkspace(refreshed);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to update member role');
    }
  };

  const handleRemoveMember = async (userId) => {
    if (!detailedWorkspace) return;
    if (!confirm('Remove this member from the team workspace?')) return;
    try {
      await workspaceApi.removeMember(detailedWorkspace.id, userId);
      setSuccessMsg('Member removed from workspace');
      const refreshed = await workspaceApi.get(detailedWorkspace.id);
      setDetailedWorkspace(refreshed);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to remove member');
    }
  };

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Workspaces & Teams</h1>
          <p className="text-slate-500 text-sm mt-0.5">
            Manage your personal workspace and collaborate securely within team boundary workspaces
          </p>
        </div>
        <button
          type="button"
          onClick={() => setIsCreateOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition shadow-sm self-start sm:self-auto"
        >
          <Plus className="w-4 h-4" />
          Create Team Workspace
        </button>
      </div>

      {successMsg && <Alert type="success" message={successMsg} onClose={() => setSuccessMsg(null)} />}
      {error && <Alert type="error" message={error} onClose={() => setError(null)} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Workspace List / Selector */}
        <div className="space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
            Available Workspaces ({workspaces.length})
          </h2>
          <div className="space-y-2">
            {workspaces.map((ws) => {
              const isSelected = activeTabWorkspace?.id === ws.id;
              const isCurrentlyActive = activeWorkspace?.id === ws.id;
              const isPersonal = ws.workspace_type === 'personal';

              return (
                <div
                  key={ws.id}
                  onClick={() => setActiveTabWorkspace(ws)}
                  className={`p-4 rounded-xl border cursor-pointer transition flex items-center justify-between ${
                    isSelected
                      ? 'border-blue-500 bg-blue-50/40 ring-1 ring-blue-500'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <div
                      className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 ${
                        isPersonal ? 'bg-indigo-50 text-indigo-600' : 'bg-blue-50 text-blue-600'
                      }`}
                    >
                      {isPersonal ? <User className="w-4 h-4" /> : <Building className="w-4 h-4" />}
                    </div>
                    <div>
                      <h4 className="text-sm font-semibold text-slate-900">{ws.name}</h4>
                      <div className="flex items-center gap-2 text-xs text-slate-400 capitalize">
                        <span>{ws.workspace_type || 'Workspace'}</span>
                        {isCurrentlyActive && (
                          <span className="text-blue-600 font-semibold">• Active</span>
                        )}
                      </div>
                    </div>
                  </div>

                  {!isCurrentlyActive ? (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        switchWorkspace(ws.id);
                      }}
                      className="text-xs px-2.5 py-1 rounded-md border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-medium"
                    >
                      Switch
                    </button>
                  ) : (
                    <span className="text-xs text-blue-600 flex items-center gap-1 font-medium">
                      <Check className="w-3.5 h-3.5" /> Selected
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Workspace Detail & Member Management Pane */}
        <div className="lg:col-span-2 space-y-6">
          {isLoadingDetail ? (
            <LoadingSpinner text="Loading workspace details..." />
          ) : !detailedWorkspace ? (
            <div className="p-8 text-center text-slate-400">Select a workspace to view details</div>
          ) : (
            <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-100">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <h3 className="text-xl font-bold text-slate-900">{detailedWorkspace.name}</h3>
                    <Badge variant={detailedWorkspace.workspace_type === 'personal' ? 'purple' : 'primary'}>
                      {detailedWorkspace.workspace_type}
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-500">ID: {detailedWorkspace.id}</p>
                  {detailedWorkspace.description && (
                    <p className="text-sm text-slate-600 mt-2">{detailedWorkspace.description}</p>
                  )}
                </div>

                {detailedWorkspace.workspace_type === 'team' && isOwner && (
                  <button
                    type="button"
                    onClick={() => setIsAddMemberOpen(true)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold transition"
                  >
                    <UserPlus className="w-3.5 h-3.5" /> Add Member
                  </button>
                )}
              </div>

              {/* Members List */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
                    <Users className="w-4 h-4 text-blue-600" />
                    Workspace Members ({detailedWorkspace.members?.length || 1})
                  </h4>
                </div>

                <div className="divide-y divide-slate-100 border border-slate-100 rounded-lg overflow-hidden">
                  {/* Owner Row */}
                  <div className="p-3.5 bg-slate-50 flex items-center justify-between">
                    <div>
                      <div className="text-sm font-semibold text-slate-800">
                        {detailedWorkspace.owner?.full_name || detailedWorkspace.owner?.email || 'Owner'}
                      </div>
                      <div className="text-xs text-slate-500">{detailedWorkspace.owner?.email}</div>
                    </div>
                    <RoleBadge role="owner" />
                  </div>

                  {/* Other members */}
                  {detailedWorkspace.members &&
                    detailedWorkspace.members
                      .filter((m) => m.user_id !== detailedWorkspace.owner_id)
                      .map((member) => (
                        <div
                          key={member.id}
                          className="p-3.5 bg-white flex items-center justify-between hover:bg-slate-50 transition"
                        >
                          <div>
                            <div className="text-sm font-semibold text-slate-800">
                              {member.user?.full_name || member.user?.email || 'Member'}
                            </div>
                            <div className="text-xs text-slate-500">{member.user?.email}</div>
                          </div>

                          <div className="flex items-center gap-3">
                            {isOwner ? (
                              <select
                                value={member.role}
                                onChange={(e) => handleUpdateRole(member.user_id, e.target.value)}
                                className="text-xs px-2 py-1 rounded border border-slate-200 bg-white focus:ring-2 focus:ring-blue-500/20"
                              >
                                <option value="viewer">Viewer</option>
                                <option value="editor">Editor</option>
                              </select>
                            ) : (
                              <RoleBadge role={member.role} />
                            )}

                            {isOwner && (
                              <button
                                type="button"
                                onClick={() => handleRemoveMember(member.user_id)}
                                className="text-slate-400 hover:text-rose-600 p-1 rounded transition"
                                title="Remove member"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Create Team Workspace Modal */}
      <Modal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} title="Create Team Workspace">
        <form onSubmit={handleCreateWorkspace} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Team Workspace Name <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={teamName}
              onChange={(e) => setTeamName(e.target.value)}
              placeholder="e.g. Platform Engineering"
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Description</label>
            <textarea
              rows={3}
              value={teamDesc}
              onChange={(e) => setTeamDesc(e.target.value)}
              placeholder="Workspace objectives and scope..."
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsCreateOpen(false)}
              className="px-4 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isCreating}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50"
            >
              {isCreating ? 'Creating...' : 'Create Workspace'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Add Member Modal */}
      <Modal isOpen={isAddMemberOpen} onClose={() => setIsAddMemberOpen(false)} title="Add Member to Workspace">
        <form onSubmit={handleAddMember} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              User Email <span className="text-rose-500">*</span>
            </label>
            <input
              type="email"
              required
              value={memberEmail}
              onChange={(e) => setMemberEmail(e.target.value)}
              placeholder="colleague@example.com"
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Assigned Role</label>
            <select
              value={memberRole}
              onChange={(e) => setMemberRole(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500/20"
            >
              <option value="editor">Editor (Can create, edit, and review)</option>
              <option value="viewer">Viewer (Read-only access)</option>
            </select>
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsAddMemberOpen(false)}
              className="px-4 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isAddingMember}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50"
            >
              {isAddingMember ? 'Adding...' : 'Add Member'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
