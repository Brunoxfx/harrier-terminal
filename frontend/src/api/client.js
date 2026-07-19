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
  patch: (id, action, options = null) => api.patch(`/jobs/${id}`, { action, options }),
  delete: (id) => api.delete(`/jobs/${id}`),
  getMessages: (id, page = 1, perPage = 50, topic = null, mediaOnly = false) =>
    api.get(`/jobs/${id}/messages`, { params: { page, per_page: perPage, topic, media_only: mediaOnly } }),
  getMedia: (id, page = 1, perPage = 50) =>
    api.get(`/jobs/${id}/media`, { params: { page, per_page: perPage } }),
  getTopics: (id) => api.get(`/jobs/${id}/topics`),
  repostMedia: (id, options = {}) => api.post(`/jobs/${id}/repost-media`, options),
}

export const albumsApi = {
  aggregate: ({ jobs = [], artist = '', limit = 50 } = {}) =>
    api.get('/albums/aggregate', {
      params: {
        jobs: jobs.length ? jobs.join(',') : undefined,
        artist: artist || undefined,
        limit,
      },
    }),
  get: (id) => api.get(`/albums/${encodeURIComponent(id)}`),
  repost: ({ selectedAlbums, destination, sessionPhone, intervalSeconds = 0, skipDuplicates = true }) =>
    api.post('/repost/albums', {
      selected_albums: selectedAlbums,
      destination,
      session_phone: sessionPhone || null,
      interval_seconds: intervalSeconds,
      skip_duplicates: skipDuplicates,
    }),
}

export const exportApi = {
  csv: (id) => `/api/export/${id}/csv`,
  json: (id) => `/api/export/${id}/json`,
  zip: (id) => `/api/export/${id}/zip`,
}

export const channelsApi = {
  list: (phone, refresh = false) => api.get('/channels', { params: { phone, refresh } }),
}

export const lookupApi = {
  search: (query, phone) => api.get('/lookup', { params: { query, phone } }),
}

export const settingsApi = {
  get: () => api.get('/settings'),
  update: (data) => api.post('/settings', data),
}

export const automationApi = {
  enqueue: (urls) => api.post('/automation/enqueue', { urls }),
  tasks: (limit = 50) => api.get('/automation/tasks', { params: { limit } }),
  cancelTask: (id) => api.post(`/automation/tasks/${id}/cancel`),
  albums: (query = '', limit = 50) => api.get('/automation/albums', { params: { query: query || undefined, limit } }),
  album: (id) => api.get(`/automation/albums/${id}`),
  renameAlbum: (id, name) => api.patch(`/automation/albums/${id}`, { name }),
  monitors: () => api.get('/automation/monitors'),
  createMonitor: (url, intervalSeconds) => api.post('/automation/monitors', { url, interval_seconds: intervalSeconds }),
  toggleMonitor: (id, active) => api.patch(`/automation/monitors/${id}`, null, { params: { active } }),
  status: () => api.get('/automation/status'),
}

export default api
