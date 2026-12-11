import axios from 'axios'
import { saveBlob } from '../utils/download'

const api = axios.create({ baseURL: '/api/v1', timeout: 10000 })
const config = (token, signal) => ({ signal, headers: token ? { Authorization: `Bearer ${token}` } : {} })

export async function readBooking(token, path, signal) {
  const { data } = await api.get(path, config(token, signal))
  return data
}

export async function writeBooking(token, path, payload, method = 'post') {
  const { data } = await api.request({ url: path, method, data: payload, ...config(token) })
  return data
}

export async function readTokenImage(token, id, signal) {
  const { data } = await api.get(`/customer/bookings/${encodeURIComponent(id)}/qr`, {
    ...config(token, signal), responseType: 'blob',
  })
  return data
}

export async function downloadToken(token, booking) {
  const data = await readTokenImage(token, booking.id)
  saveBlob(data, `${booking.token_number.replace(/[^a-z0-9-]/gi, '_')}.png`)
}

export async function decodeQr(file) {
  if (!['image/png', 'image/jpeg'].includes(file.type) || file.size > 5 * 1024 * 1024) return null
  const { default: jsQR } = await import('jsqr')
  const image = await createImageBitmap(file)
  try {
    const canvas = document.createElement('canvas')
    const scale = Math.min(1, 1600 / Math.max(image.width, image.height))
    canvas.width = Math.max(1, Math.round(image.width * scale))
    canvas.height = Math.max(1, Math.round(image.height * scale))
    const context = canvas.getContext('2d', { willReadFrequently: true })
    context.drawImage(image, 0, 0, canvas.width, canvas.height)
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height)
    return jsQR(pixels.data, canvas.width, canvas.height)?.data || null
  } finally {
    image.close()
  }
}

export async function downloadBookingReport(token, path, filename) {
  const { data } = await api.get(path, { ...config(token), responseType: 'blob' })
  saveBlob(data, filename)
}
