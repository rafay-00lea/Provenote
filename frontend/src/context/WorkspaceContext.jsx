import { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { workspaceApi } from '../api/workspaces';
import { useAuth } from './AuthContext';

const WorkspaceContext = createContext(null);

export function WorkspaceProvider({ children }) {
  const { user, isAuthenticated } = useAuth();
  const [workspaces, setWorkspaces] = useState([]);
  const [activeWorkspace, setActiveWorkspace] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  const refreshWorkspaces = useCallback(async () => {
    if (!isAuthenticated) {
      setWorkspaces([]);
      setActiveWorkspace(null);
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const data = await workspaceApi.list();
      setWorkspaces(data);

      // Preserve previously selected or select first
      const savedId = localStorage.getItem('activeWorkspaceId');
      const found = data.find((w) => w.id === savedId) || data[0];
      if (found) {
        setActiveWorkspace(found);
        localStorage.setItem('activeWorkspaceId', found.id);
      } else {
        setActiveWorkspace(null);
        localStorage.removeItem('activeWorkspaceId');
      }
    } catch (err) {
      console.error('Failed to load workspaces:', err);
      setError(err.response?.data?.detail || 'Failed to load workspaces');
    } finally {
      setIsLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    refreshWorkspaces();
  }, [refreshWorkspaces]);

  const switchWorkspace = (workspaceOrId) => {
    const ws = typeof workspaceOrId === 'string'
      ? workspaces.find((w) => w.id === workspaceOrId)
      : workspaceOrId;
    if (ws) {
      setActiveWorkspace(ws);
      localStorage.setItem('activeWorkspaceId', ws.id);
    }
  };

  // Compute permissions in active workspace
  const isOwner = Boolean(
    user && activeWorkspace && (activeWorkspace.owner_id === user.id || user.is_superuser)
  );

  // Check role from members if available, or owner default
  let currentRole = 'viewer';
  if (isOwner) {
    currentRole = 'owner';
  } else if (activeWorkspace && activeWorkspace.members && user) {
    const member = activeWorkspace.members.find((m) => m.user_id === user.id);
    if (member) {
      currentRole = member.role;
    }
  }

  const isEditor = isOwner || currentRole === 'editor';
  const isViewer = Boolean(user && activeWorkspace);

  return (
    <WorkspaceContext.Provider
      value={{
        workspaces,
        activeWorkspace,
        isLoading,
        error,
        currentRole,
        isOwner,
        isEditor,
        isViewer,
        switchWorkspace,
        refreshWorkspaces,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context) {
    throw new Error('useWorkspace must be used within a WorkspaceProvider');
  }
  return context;
}
