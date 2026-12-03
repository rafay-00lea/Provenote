import api from './client';

export const workspaceApi = {
  list: async () => {
    const res = await api.get('/workspaces/');
    return res.data;
  },

  create: async (data) => {
    const res = await api.post('/workspaces/', data);
    return res.data;
  },

  get: async (id) => {
    const res = await api.get(`/workspaces/${id}`);
    return res.data;
  },

  update: async (id, data) => {
    const res = await api.put(`/workspaces/${id}`, data);
    return res.data;
  },

  addMember: async (workspaceId, { email, role }) => {
    const res = await api.post(`/workspaces/${workspaceId}/members`, { email, role });
    return res.data;
  },

  updateMember: async (workspaceId, userId, role) => {
    const res = await api.put(`/workspaces/${workspaceId}/members/${userId}`, { role });
    return res.data;
  },

  removeMember: async (workspaceId, userId) => {
    const res = await api.delete(`/workspaces/${workspaceId}/members/${userId}`);
    return res.data;
  },
};
