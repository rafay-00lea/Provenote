import api from './client';

export const knowledgeApi = {
  list: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/knowledge/`, { params });
    return res.data;
  },

  get: async (workspaceId, itemId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/knowledge/${itemId}`, { params });
    return res.data;
  },

  create: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/knowledge/`, data);
    return res.data;
  },

  update: async (workspaceId, itemId, data) => {
    const res = await api.put(`/workspaces/${workspaceId}/knowledge/${itemId}`, data);
    return res.data;
  },

  getHistory: async (workspaceId, itemId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/knowledge/${itemId}/history`, { params });
    return res.data;
  },

  getLatest: async (workspaceId, itemId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/knowledge/${itemId}/latest`, { params });
    return res.data;
  },

  compare: async (workspaceId, itemId, otherItemId) => {
    const res = await api.get(`/workspaces/${workspaceId}/knowledge/${itemId}/compare/${otherItemId}`);
    return res.data;
  },

  archive: async (workspaceId, itemId) => {
    const res = await api.patch(`/workspaces/${workspaceId}/knowledge/${itemId}/archive`);
    return res.data;
  },
};
