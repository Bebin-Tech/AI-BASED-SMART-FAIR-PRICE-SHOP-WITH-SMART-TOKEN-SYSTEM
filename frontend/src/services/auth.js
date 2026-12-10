import axios from 'axios'

const api = axios.create({ baseURL: '/api/v1', timeout: 10000 })
const bearer = token => ({ headers: { Authorization: `Bearer ${token}` } })

export const statusOf = error => error.response?.status

async function loadAccount({ access_token: token }) {
  const { data: account } = await api.get('/auth/me', bearer(token))
  return { token, account }
}

export async function authenticate(method, details) {
  const { data } = await api.post(`/auth/${method}`, details)
  return loadAccount(data)
}

let pendingRefresh

export function refreshSession() {
  if (!pendingRefresh) {
    const rotate = async () => {
      try {
        return await authenticate('refresh')
      } catch (error) {
        if (statusOf(error) === 401) return null
        throw error
      }
    }
    // Cookie rotation is single-use. Serialize concurrent refreshes across tabs when available.
    const request = navigator.locks ? navigator.locks.request('fps-session-refresh', rotate) : rotate()
    pendingRefresh = request.finally(() => { pendingRefresh = undefined })
  }
  return pendingRefresh
}

export const endSession = token => api.post('/auth/logout', null, bearer(token))
export const checkShop = (token, shopId) => api.get(`/shops/${encodeURIComponent(shopId)}/access`, bearer(token))
