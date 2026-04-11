import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

export const authApi = {
  requestCode: (phone) => api.post('/auth/request-code', { phone }),
  verifyCode: (phone, code, password) => api.post('/auth/verify-code', { phone, code, password }),
  getQr: (sessionId) => api.get(`/auth/qr/${sessionId}`),
  pollQr: (sessionId) => api.get(`/auth/qr/${sessionId}/poll`),
  getSessions: () => api.get('/auth/sessions'),
  logout: (phone) => api.delete(`/auth/sessions/${encodeURIComponent(phone)}`),
  accountStatus: () => api.get('/auth/account-status'),
}

export const jobsApi = {
  list: () => api.get('/jobs'),
  create: (channelTarget, sessionPhone, options = {}) =>
    api.post('/jobs', { channel_target: channelTarget, session_phone: sessionPhone, options }),
  get: (id) => api.get(`/jobs/${id}`),
  patch: (id, action) => api.patch(`/jobs/${id}`, { action }),
  delete: (id) => api.delete(`/jobs/${id}`),
  getMessages: (id, page = 1, perPage = 50, topic = null, mediaOnly = false) =>
    api.get(`/jobs/${id}/messages`, { params: { page, per_page: perPage, topic, media_only: mediaOnly } }),
  getMedia: (id, page = 1, perPage = 50) =>
    api.get(`/jobs/${id}/media`, { params: { page, per_page: perPage } }),
  getTopics: (id) => api.get(`/jobs/${id}/topics`),
}

export const exportApi = {
  csv: (id) => `/api/export/${id}/csv`,
  json: (id) => `/api/export/${id}/json`,
  zip: (id) => `/api/export/${id}/zip`,
}

export const channelsApi = {
  list: (phone) => api.get('/channels', { params: { phone } }),
}

export const lookupApi = {
  search: (query, phone) => api.get('/lookup', { params: { query, phone } }),
}

export const settingsApi = {
  get: () => api.get('/settings'),
  update: (data) => api.post('/settings', data),
}

export default api
