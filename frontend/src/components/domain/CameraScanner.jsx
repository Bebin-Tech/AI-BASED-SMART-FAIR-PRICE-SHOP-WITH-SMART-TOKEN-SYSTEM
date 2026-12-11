import { useEffect, useRef, useState } from 'react'
import { Camera } from 'lucide-react'
import { useLanguage } from '../../context/language'
import { AlertBanner, Button } from '../ui'

export function CameraScanner({ onScan, disabled }) {
  const { t } = useLanguage()
  const [enabled, setEnabled] = useState(false)
  const [failed, setFailed] = useState(false)
  const video = useRef(null)
  const callback = useRef(onScan)
  useEffect(() => { callback.current = onScan }, [onScan])
  useEffect(() => {
    if (!enabled) return
    let stream
    let timer
    let disposed = false
    const frame = document.createElement('canvas')
    const context = frame.getContext('2d', { willReadFrequently: true })

    async function start() {
      try {
        const { default: decode } = await import('jsqr')
        if (disposed) return
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
        if (disposed) { stream.getTracks().forEach(track => track.stop()); return }
        const player = video.current
        player.srcObject = stream
        await player.play()
        if (disposed) return
        timer = window.setInterval(() => {
          if (!player.videoWidth || !context) return
          const scale = Math.min(1, 640 / Math.max(player.videoWidth, player.videoHeight))
          frame.width = Math.round(player.videoWidth * scale)
          frame.height = Math.round(player.videoHeight * scale)
          context.drawImage(player, 0, 0, frame.width, frame.height)
          const pixels = context.getImageData(0, 0, frame.width, frame.height)
          const code = decode(pixels.data, pixels.width, pixels.height)?.data
          if (code) {
            window.clearInterval(timer)
            setEnabled(false)
            callback.current(code)
          }
        }, 250)
      } catch {
        if (!disposed) { setFailed(true); setEnabled(false) }
      }
    }
    start()
    return () => {
      disposed = true
      window.clearInterval(timer)
      stream?.getTracks().forEach(track => track.stop())
    }
  }, [enabled])

  if (!navigator.mediaDevices?.getUserMedia) return null
  return <div className="civic-camera">
    <Button type="button" variant="secondary" disabled={disabled} onClick={() => { setFailed(false); setEnabled(!enabled) }}>
      <Camera size={20} strokeWidth={1.75} aria-hidden="true" />{t(enabled ? 'cameraStop' : 'cameraStart')}
    </Button>
    {enabled && <div className="camera-viewport"><video ref={video} playsInline muted aria-label={t('cameraPreview')} /><span aria-hidden="true" /></div>}
    {failed && <AlertBanner tone="warning">{t('cameraUnavailable')}</AlertBanner>}
  </div>
}
