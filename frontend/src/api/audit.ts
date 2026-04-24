import client from './client'

export function createAuditTask(data: Record<string, any>) {
  return client.post('/audit/tasks', data)
}

export function listAuditTasks() {
  return client.get('/audit/tasks')
}

export function getAuditTask(id: number) {
  return client.get(`/audit/tasks/${id}`)
}
