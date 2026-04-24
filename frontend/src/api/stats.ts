import client from './client'

export function getStatsSummary() {
  return client.get('/stats/summary')
}

export function getDeviceCharts(sn: string) {
  return client.get(`/stats/charts/${sn}`)
}

export function getActiveAlerts() {
  return client.get('/stats/alerts')
}
