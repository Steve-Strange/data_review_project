import client from './client'

export function listSessions(params: Record<string, any> = {}) {
  return client.get('/sessions', { params })
}

export function getSession(id: string) {
  return client.get(`/sessions/${id}`)
}

export function getSessionCameras(id: string) {
  return client.get(`/sessions/${id}/cameras`)
}

export function getFrameGaps(id: string) {
  return client.get(`/sessions/${id}/frame-gaps`)
}

export function getSessionVideos(id: string) {
  return client.get(`/sessions/${id}/videos`)
}

export function videoUrl(id: string, relativePath: string) {
  return `/api/v1/sessions/${id}/video/${relativePath}`
}

export function setManualLabel(id: string, label: string, notes?: string) {
  return client.put(`/sessions/${id}/audit-label`, { label, notes })
}

export function triggerScan() {
  return client.post('/sessions/scan')
}
