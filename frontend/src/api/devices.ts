import client from './client'

export function listDevices() {
  return client.get('/devices')
}

export function getDevice(sn: string) {
  return client.get(`/devices/${sn}`)
}

export function getDeviceAlerts(sn: string) {
  return client.get(`/devices/${sn}/alerts`)
}

export function postHeartbeat(sn: string, data: Record<string, any>) {
  return client.post(`/devices/${sn}/heartbeat`, data)
}
