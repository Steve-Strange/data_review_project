import axios, { AxiosError } from 'axios'

const client = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

client.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const res = error.response
    if (res && (res.status === 307 || res.status === 308)) {
      const location = res.headers['location']
      if (location) {
        const url = new URL(location)
        const newPath = url.pathname + url.search
        return client.request({
          method: res.config.method || 'GET',
          url: newPath,
          data: res.config.data,
          params: res.config.params,
        })
      }
    }
    return Promise.reject(error)
  },
)

export default client
