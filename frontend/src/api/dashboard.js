import api from './client';

export const dashboardApi = {
  get: async (workspaceId) => {
    const res = await api.get(`/workspaces/${workspaceId}/dashboard`);
    return res.data;
  },
};
