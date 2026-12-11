import { useEffect, useState } from 'react'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { readTokenImage } from '../../services/bookings'
import { Button, ErrorState, Skeleton } from '../ui'

export function TokenQr({ id }) {
  const { authorized } = useAuth()
  const { t } = useLanguage()
  const [visible, setVisible] = useState(false)
  const [image, setImage] = useState(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!visible) return
    const controller = new AbortController()
    let url
    authorized(token => readTokenImage(token, id, controller.signal)).then(
      blob => {
        if (controller.signal.aborted) return
        url = URL.createObjectURL(blob)
        setImage(url)
      },
      () => { if (!controller.signal.aborted) setFailed(true) },
    )
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url) }
  }, [id, authorized, visible, attempt])
  if (!visible) return <Button type="button" variant="secondary" onClick={() => setVisible(true)}>{t('showQr')}</Button>
  if (failed) return <ErrorState onRetry={() => { setFailed(false); setAttempt(attempt + 1) }}>{t('unavailable')}</ErrorState>
  if (!image) return <Skeleton label={t('working')} />
  return <img className="civic-qr" src={image} alt={t('tokenQr')} />
}
