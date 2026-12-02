const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

// The sign-in token is kept in the browser and sent with each request. A cookie would not work:
// the site and the backend are on different addresses, and iPhones block cookies between two sites.
async function request(path, options = {}) {
  const token = typeof window !== 'undefined' && localStorage.getItem('rd_token')
  const res = await fetch(`${API}${path}`, {
    // give up after 30 seconds, so a dead connection shows an error and not an endless wait (older iPhones lack this)
    signal: AbortSignal.timeout ? AbortSignal.timeout(30000) : undefined,
    ...options,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers },
  })
  if (res.status === 401 && path !== '/login') {
    // the sign-in has run out: forget it and show the passcode screen again
    localStorage.removeItem('rd_token')
    localStorage.removeItem('rd_role')
    window.location.reload()
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    // a rejected form comes back as a list of problems; our own checks' sentences start "Value error, "
    const own = Array.isArray(err.detail) && err.detail.map(d => d.msg || '').find(m => m.startsWith('Value error, '))
    throw Object.assign(new Error(typeof err.detail === 'string' ? err.detail : own ? own.slice(13) : 'Please check your details and try again.'), { status: res.status })
  }
  return res.json()
}
const send = (method, path, data) => request(path, { method, body: JSON.stringify(data) })

// Sign-in
export const fetchConfig = () => request('/config')
export const login = (passcode) => send('POST', '/login', { passcode })
export const wakeBackend = () => request('/health').catch(() => {})

// Team
export const fetchLinks = () => request('/links')
export const fetchAnnouncements = () => request('/announcements')
export const fetchGiving = () => request('/giving')
// a random id this phone keeps, so Ezra's 20-a-minute limit counts each phone, not each stadium network
function deviceId() {
  try {
    let id = localStorage.getItem('rd_device')
    if (!id) localStorage.setItem('rd_device', id = Math.random().toString(36).slice(2) + Date.now().toString(36))
    return id
  } catch { return '' }
}
export const askEzra = (question, history) => request('/chat', { method: 'POST', body: JSON.stringify({ question, history }), headers: { 'X-Device': deviceId() } })
export const logQuestion = (data) => send('POST', '/questions', data)
export const fetchMyQuestions = (name) => request(`/questions?logged_by=${encodeURIComponent(name)}`)

// Lost and Found
export const fetchLost = () => request('/lost')
export const logLostItem = (data) => send('POST', '/lost', data)
export const addLostPhoto = (id, photo) => send('PUT', `/lost/${id}/photo`, { photo })
// a picture can't send the sign-in header, so when there is a token it rides in the address
export function lostPhotoUrl(id) {
  const token = typeof window !== 'undefined' && localStorage.getItem('rd_token')
  return `${API}/lost/${id}/photo${token ? `?token=${encodeURIComponent(token)}` : ''}`
}
// the picture of an item being handed over; leads only
export const handoverPhotoUrl = (id) => `${API}/lost/${id}/handover-photo?token=${encodeURIComponent(localStorage.getItem('rd_token') || '')}`

// Admin. resource is 'links', 'announcements', 'knowledge' or 'giving'
export const adminList = (resource) => request(`/admin/${resource}`)
export const adminCreate = (resource, data) => send('POST', `/admin/${resource}`, data)
export const adminUpdate = (resource, id, data) => send('PUT', `/admin/${resource}/${id}`, data)
export const adminDelete = (resource, id) => request(`/admin/${resource}/${id}`, { method: 'DELETE' })
export const adminQuestions = (status) => request(`/admin/questions${status ? `?status=${status}` : ''}`)
export const adminAnswer = (id, data) => send('PUT', `/admin/questions/${id}/answer`, data)
export const adminUpdateAnswer = (id, data) => send('PUT', `/admin/questions/${id}/answer-update`, data)
export const adminRelease = (id, data) => send('PUT', `/admin/lost/${id}/release`, data)
export const adminTeach = (id) => request(`/admin/questions/${id}/teach`, { method: 'POST' })
export const adminUndoTeach = (id) => request(`/admin/questions/${id}/undo-teach`, { method: 'POST' })
// reading a long document takes a while, so this one waits up to 5 minutes
export const adminImport = (data) => request('/admin/knowledge/import', {
  method: 'POST', body: JSON.stringify(data), signal: AbortSignal.timeout ? AbortSignal.timeout(300000) : undefined,
})
