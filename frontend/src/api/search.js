import api from './client';

export const searchApi = {
  search: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/search`, { params });
    return res.data;
  },
};
