import { useEffect, useState } from 'react'
import { useAuth } from '../context/auth'
import { readBooking } from '../services/bookings'

const initial = { data: null, connection: 'connecting', failed: false }

function websocketUrl(path) {
  const url = new URL(path, import.meta.env.VITE_FPS_WS_ORIGIN || window.location.origin)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return url
}

export function useLiveQueue(path, socketPath) {
  const { authorized, session } = useAuth()
  const token = session?.token
  const [state, setState] = useState(initial)

  useEffect(() => {
    if (!path || !token) return
    let mounted = true
    let socket
    let retryTimer
    let delay = 1000
    let liveReceived = false
    const controller = new AbortController()
    setState(initial)

    async function loadSnapshot() {
      try {
        const data = await authorized(key => readBooking(key, path, controller.signal))
        if (mounted && !liveReceived) setState(previous => ({ ...previous, data, failed: false }))
      } catch (error) {
        if (!mounted) return
        if ([403, 404].includes(error.response?.status)) {
          clearTimeout(retryTimer)
          if (socket) socket.onclose = null
          socket?.close()
          setState({ data: null, connection: 'denied', failed: true })
        } else if (!liveReceived) {
          setState(previous => ({ ...previous, failed: true }))
        }
      }
    }

    function connect() {
      socket = new WebSocket(websocketUrl(socketPath))
      socket.onopen = () => socket.send(token)
      socket.onmessage = event => {
        if (!mounted) return
        const message = JSON.parse(event.data)
        if (message.type !== 'snapshot') return
        liveReceived = true
        delay = 1000
        setState({ data: message.queue, connection: 'live', failed: false })
      }
      socket.onclose = event => {
        if (!mounted) return
        liveReceived = false
        if ([4403, 4404].includes(event.code)) {
          setState({ data: null, connection: 'denied', failed: true })
          return
        }
        setState(previous => ({ ...previous, connection: 'reconnecting' }))
        retryTimer = setTimeout(connect, delay)
        delay = Math.min(delay * 2, 8000)
        loadSnapshot()
      }
    }

    loadSnapshot()
    connect()

    return () => {
      mounted = false
      controller.abort()
      clearTimeout(retryTimer)
      if (socket) {
        socket.onclose = null
        socket.close()
      }
    }
  }, [authorized, path, socketPath, token])

  return {
    ...state,
    update: data => setState(previous => ({ ...previous, data, failed: false })),
  }
}
