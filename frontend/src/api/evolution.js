import api from './client';

export const evolutionApi = {
  getNoteEvolution: async (workspaceId, rootItemId) => {
    const res = await api.get(`/workspaces/${workspaceId}/evolution/note/${rootItemId}`);
    return res.data;
  },

  getDecisionEvolution: async (workspaceId, decisionId) => {
    const res = await api.get(`/workspaces/${workspaceId}/evolution/decision/${decisionId}`);
    return res.data;
  },
};
