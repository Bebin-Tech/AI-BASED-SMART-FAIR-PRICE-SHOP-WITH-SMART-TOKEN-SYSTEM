import axios from 'axios'
import { saveBlob } from '../utils/download'

export async function downloadForecast(token, shopId, search) {
  const { data } = await axios.get(`/api/v1/shops/${encodeURIComponent(shopId)}/demand-forecast.csv`, {
    headers: { Authorization: `Bearer ${token}` }, params: { q: search }, responseType: 'blob', timeout: 30000,
  })
  saveBlob(data, `stock-forecast-${shopId}.csv`)
}
