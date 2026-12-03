import api from './client';

export const decisionsApi = {
  list: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/decisions/`, { params });
    return res.data;
  },

  get: async (workspaceId, decisionId) => {
    const res = await api.get(`/workspaces/${workspaceId}/decisions/${decisionId}`);
    return res.data;
  },

  create: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/decisions/`, data);
    return res.data;
  },

  update: async (workspaceId, decisionId, data) => {
    const res = await api.put(`/workspaces/${workspaceId}/decisions/${decisionId}`, data);
    return res.data;
  },

  updateStatus: async (workspaceId, decisionId, status) => {
    const res = await api.patch(`/workspaces/${workspaceId}/decisions/${decisionId}/status`, { status });
    return res.data;
  },

  attachEvidence: async (workspaceId, decisionId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/decisions/${decisionId}/evidence`, data);
    return res.data;
  },

  listEvidence: async (workspaceId, decisionId) => {
    const res = await api.get(`/workspaces/${workspaceId}/decisions/${decisionId}/evidence`);
    return res.data;
  },

  getHistory: async (workspaceId, decisionId) => {
    const res = await api.get(`/workspaces/${workspaceId}/decisions/${decisionId}/history`);
    return res.data;
  },
};
