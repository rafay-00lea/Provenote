import api from './client';

export const tasksApi = {
  // Projects
  listProjects: async (workspaceId) => {
    const res = await api.get(`/workspaces/${workspaceId}/projects`);
    return res.data;
  },
  getProject: async (workspaceId, projectId) => {
    const res = await api.get(`/workspaces/${workspaceId}/projects/${projectId}`);
    return res.data;
  },
  createProject: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/projects`, data);
    return res.data;
  },
  updateProject: async (workspaceId, projectId, data) => {
    const res = await api.patch(`/workspaces/${workspaceId}/projects/${projectId}`, data);
    return res.data;
  },
  createProjectFromNote: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/projects/from-note`, data);
    return res.data;
  },
  linkProjectEntity: async (workspaceId, projectId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/projects/${projectId}/links`, data);
    return res.data;
  },

  // Tasks
  listTasks: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/tasks`, { params });
    return res.data;
  },
  getTask: async (workspaceId, taskId) => {
    const res = await api.get(`/workspaces/${workspaceId}/tasks/${taskId}`);
    return res.data;
  },
  createTask: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/tasks`, data);
    return res.data;
  },
  createTaskFromSource: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/tasks/from-source`, data);
    return res.data;
  },
  updateTask: async (workspaceId, taskId, data) => {
    const res = await api.patch(`/workspaces/${workspaceId}/tasks/${taskId}`, data);
    return res.data;
  },
  updateTaskStatus: async (workspaceId, taskId, status) => {
    const res = await api.patch(`/workspaces/${workspaceId}/tasks/${taskId}/status`, { status });
    return res.data;
  },
  syncChecklist: async (workspaceId, taskId, direction = 'task_to_note') => {
    const res = await api.post(`/workspaces/${workspaceId}/tasks/${taskId}/sync-checklist`, { direction });
    return res.data;
  },
  getReminders: async (workspaceId, days = 3) => {
    const res = await api.get(`/workspaces/${workspaceId}/tasks/reminders`, { params: { days } });
    return res.data;
  },

  // Task Suggestions
  scanNoteSuggestions: async (workspaceId, noteId) => {
    const res = await api.post(`/workspaces/${workspaceId}/notes/${noteId}/task-suggestions/scan`);
    return res.data;
  },
  listNoteSuggestions: async (workspaceId, noteId, status = 'suggested') => {
    const res = await api.get(`/workspaces/${workspaceId}/notes/${noteId}/task-suggestions`, {
      params: status ? { status } : {},
    });
    return res.data;
  },
  acceptSuggestion: async (workspaceId, suggestionId, data = {}) => {
    const res = await api.post(`/workspaces/${workspaceId}/task-suggestions/${suggestionId}/accept`, data);
    return res.data;
  },
  rejectSuggestion: async (workspaceId, suggestionId) => {
    const res = await api.post(`/workspaces/${workspaceId}/task-suggestions/${suggestionId}/reject`);
    return res.data;
  },
};
