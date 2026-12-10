import axios from 'axios'

const api = axios.create({ baseURL: '/api/v1', timeout: 5000 })

export async function checkReadiness(signal) {
  try {
    const { data } = await api.get('/health/ready', { signal })
    return data?.status === 'ok' && data?.database === 'connected' ? 'connected' : 'unknown'
  } catch (error) {
    if (axios.isCancel(error)) throw error
    return error.response?.status === 503 && error.response.data?.database === 'unavailable'
      ? 'unavailable'
      : 'unknown'
  }
}
