import api from './client';

export const aiApi = {
  ask: async (workspaceId, question, options = undefined) => {
    const payload = options && Object.keys(options).length > 0 ? { question, ...options } : { question };
    const res = await api.post(`/workspaces/${workspaceId}/ai/query`, payload);
    return res.data;
  },

  summarize: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/ai/summarize`, data);
    return res.data;
  },

  submitFeedback: async (workspaceId, interactionId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/ai/interactions/${interactionId}/feedback`, data);
    return res.data;
  },

  listInteractions: async (workspaceId) => {
    const res = await api.get(`/workspaces/${workspaceId}/ai/interactions`);
    return res.data;
  },
};
