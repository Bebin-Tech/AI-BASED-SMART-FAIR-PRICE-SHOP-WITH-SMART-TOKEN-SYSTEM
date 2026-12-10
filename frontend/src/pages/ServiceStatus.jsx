import { Button } from '../components/ui'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { useLanguage } from '../context/language'
import { checkReadiness } from '../services/health'

const statusLabels = { checking: 'checking', connected: 'connected', unavailable: 'dbUnavailable', unknown: 'unknown' }

export function ServiceStatus({ standalone = false }) {
  const { t } = useLanguage()
  const [attempt, setAttempt] = useState(0)
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    const controller = new AbortController()
    checkReadiness(controller.signal).then(result => {
      if (!controller.signal.aborted) setStatus(result)
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('unknown')
    })
    return () => controller.abort()
  }, [attempt])

  const panel = (
    <section className={standalone ? 'content-card message-card' : 'content-card'}>
      <h1>{t('statusTitle')}</h1>
      <p className="muted" role="status">{t(statusLabels[status])}</p>
      <Button variant="secondary" className="action-link" disabled={status === 'checking'} onClick={() => {
        setStatus('checking')
        setAttempt(previous => previous + 1)
      }}>{t('retry')}</Button>
      {standalone && <Link className="action-link" to="/">{t('returnPortal')}</Link>}
    </section>
  )
  if (!standalone) return panel

  return (
    <>
      <header className="public-header"><div className="header-content"><Brand /><LanguageSwitch /></div></header>
      <main>{panel}</main>
    </>
  )
}
