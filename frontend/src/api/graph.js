import api from './client';

export const graphApi = {
  listLinks: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/links`, { params });
    return res.data;
  },

  createLink: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/links`, data);
    return res.data;
  },

  deleteLink: async (workspaceId, linkId) => {
    await api.delete(`/workspaces/${workspaceId}/links/${linkId}`);
  },

  getNoteBacklinks: async (workspaceId, noteId) => {
    const res = await api.get(`/workspaces/${workspaceId}/notes/${noteId}/backlinks`);
    return res.data;
  },

  getGraph: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/graph`, { params });
    return res.data;
  },

  getImpact: async (workspaceId, entityType, entityId) => {
    const res = await api.get(`/workspaces/${workspaceId}/impact/${entityType}/${entityId}`);
    return res.data;
  },
};
