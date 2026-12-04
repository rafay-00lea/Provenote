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

  listTemplates: async (workspaceId) => {
    const res = await api.get(`/workspaces/${workspaceId}/templates`);
    return res.data;
  },

  updatePageTags: async (workspaceId, rootId, tags) => {
    const res = await api.patch(`/workspaces/${workspaceId}/pages/${rootId}/tags`, { tags });
    return res.data;
  },

  listAttachments: async (workspaceId, rootId) => {
    const res = await api.get(`/workspaces/${workspaceId}/pages/${rootId}/attachments`);
    return res.data;
  },

  uploadAttachment: async (workspaceId, rootId, file) => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await api.post(
      `/workspaces/${workspaceId}/pages/${rootId}/attachments`,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return res.data;
  },

  downloadAttachment: async (workspaceId, rootId, attachmentId) => {
    const res = await api.get(
      `/workspaces/${workspaceId}/pages/${rootId}/attachments/${attachmentId}/download`,
      { responseType: 'blob' }
    );
    return res.data;
  },

  deleteAttachment: async (workspaceId, rootId, attachmentId) => {
    await api.delete(`/workspaces/${workspaceId}/pages/${rootId}/attachments/${attachmentId}`);
  },

  restorePageVersion: async (workspaceId, rootId, data) => {
    const res = await api.post(`/workspaces/${workspaceId}/pages/${rootId}/restore`, data);
    return res.data;
  },

  listArchivedPages: async (workspaceId) => {
    const res = await api.get(`/workspaces/${workspaceId}/pages/archived`);
    return res.data;
  },
};
