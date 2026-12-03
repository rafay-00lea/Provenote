import api from './client';

export const reviewsApi = {
  list: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/reviews/`, { params });
    return res.data;
  },

  scanStale: async (workspaceId) => {
    const res = await api.get(`/workspaces/${workspaceId}/reviews/stale`);
    return res.data;
  },

  createConflict: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/reviews/conflicts`, data);
    return res.data;
  },

  getFlag: async (workspaceId, flagId) => {
    const res = await api.get(`/workspaces/${workspaceId}/reviews/${flagId}`);
    return res.data;
  },

  applyAction: async (workspaceId, flagId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/reviews/${flagId}/action`, data);
    return res.data;
  },

  dismiss: async (workspaceId, flagId) => {
    const res = await api.post(`/workspaces/${workspaceId}/reviews/${flagId}/dismiss`);
    return res.data;
  },

  confirm: async (workspaceId, flagId) => {
    const res = await api.post(`/workspaces/${workspaceId}/reviews/${flagId}/confirm`);
    return res.data;
  },

  defer: async (workspaceId, flagId, deferUntil, notes) => {
    const res = await api.post(`/workspaces/${workspaceId}/reviews/${flagId}/defer`, {
      action: 'defer',
      defer_until: deferUntil,
      notes,
    });
    return res.data;
  },

  resolve: async (workspaceId, flagId) => {
    const res = await api.post(`/workspaces/${workspaceId}/reviews/${flagId}/resolve`);
    return res.data;
  },

  getHistory: async (workspaceId, flagId) => {
    const res = await api.get(`/workspaces/${workspaceId}/reviews/${flagId}/history`);
    return res.data;
  },
};
