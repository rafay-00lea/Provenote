import api from './client';

export const gapsApi = {
  scan: async (workspaceId) => {
    const res = await api.post(`/workspaces/${workspaceId}/gaps/scan`);
    return res.data;
  },
  list: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/gaps`, { params });
    return res.data;
  },
  review: async (workspaceId, gapId, payload) => {
    const res = await api.post(`/workspaces/${workspaceId}/gaps/${gapId}/review`, payload);
    return res.data;
  },
  getDecisionCompleteness: async (workspaceId, decisionId) => {
    const res = await api.get(`/workspaces/${workspaceId}/decisions/${decisionId}/completeness`);
    return res.data;
  },
};
