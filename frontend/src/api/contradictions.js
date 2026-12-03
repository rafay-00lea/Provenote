import api from './client';

export const contradictionsApi = {
  scan: async (workspaceId, payload = {}) => {
    const res = await api.post(`/workspaces/${workspaceId}/contradictions/scan`, payload);
    return res.data;
  },
  list: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/contradictions`, { params });
    return res.data;
  },
  get: async (workspaceId, candidateId) => {
    const res = await api.get(`/workspaces/${workspaceId}/contradictions/${candidateId}`);
    return res.data;
  },
  review: async (workspaceId, candidateId, payload) => {
    const res = await api.post(`/workspaces/${workspaceId}/contradictions/${candidateId}/review`, payload);
    return res.data;
  },
};
