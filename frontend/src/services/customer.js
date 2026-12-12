import axios from 'axios'

const api = axios.create({ baseURL: '/api/v1/customer', timeout: 10000 })
const config = (token, signal) => ({ signal, headers: { Authorization: `Bearer ${token}` } })

export async function readCustomer(token, path, signal) {
  const { data } = await api.get(path, config(token, signal))
  return data
}

export async function saveCustomer(token, path, payload) {
  const { data } = await api.put(path, payload, config(token))
  return data
}

export async function findNearestShops(token, search, signal) {
  const { data } = await api.post('/shops/nearest', JSON.parse(search), config(token, signal))
  return data
}

export async function readDistricts(token, signal) {
  const limit = 100
  const items = []
  let hasMore
  do {
    const page = await readCustomer(token, `/districts?limit=${limit}&offset=${items.length}`, signal)
    items.push(...page.items)
    hasMore = page.has_more
  } while (hasMore)
  return items
}
