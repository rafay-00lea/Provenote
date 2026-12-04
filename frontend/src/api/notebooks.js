import api from './client';

export const notebooksApi = {
  getTree: async (workspaceId, params = {}) => {
    const res = await api.get(`/workspaces/${workspaceId}/page-tree`, { params });
    return res.data;
  },

  listNotebooks: async (workspaceId) => {
    const res = await api.get(`/workspaces/${workspaceId}/notebooks`);
    return res.data;
  },

  createNotebook: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/notebooks`, data);
    return res.data;
  },

  archiveNotebook: async (workspaceId, notebookId) => {
    const res = await api.post(`/workspaces/${workspaceId}/notebooks/${notebookId}/archive`);
    return res.data;
  },

  createPage: async (workspaceId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/pages`, data);
    return res.data;
  },

  movePage: async (workspaceId, rootId, data) => {
    const res = await api.patch(`/workspaces/${workspaceId}/pages/${rootId}/move`, data);
    return res.data;
  },

  renamePage: async (workspaceId, rootId, title) => {
    const res = await api.patch(`/workspaces/${workspaceId}/pages/${rootId}/rename`, { title });
    return res.data;
  },

  archivePage: async (workspaceId, rootId) => {
    const res = await api.post(`/workspaces/${workspaceId}/pages/${rootId}/archive`);
    return res.data;
  },

  restorePage: async (workspaceId, rootId) => {
    const res = await api.post(`/workspaces/${workspaceId}/pages/${rootId}/restore-page`);
    return res.data;
  },

  getDraft: async (workspaceId, rootId) => {
    const res = await api.get(`/workspaces/${workspaceId}/pages/${rootId}/draft`);
    return res.data;
  },

  putDraft: async (workspaceId, rootId, data) => {
    const res = await api.put(`/workspaces/${workspaceId}/pages/${rootId}/draft`, data);
    return res.data;
  },

  savePageVersion: async (workspaceId, rootId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/pages/${rootId}/versions`, data);
    return res.data;
  },
};
