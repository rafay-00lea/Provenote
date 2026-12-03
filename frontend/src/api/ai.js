import api from './client';

export const aiApi = {
  ask: async (workspaceId, question) => {
    const res = await api.post(`/workspaces/${workspaceId}/ai/query`, { question });
    return res.data;
  },
};
