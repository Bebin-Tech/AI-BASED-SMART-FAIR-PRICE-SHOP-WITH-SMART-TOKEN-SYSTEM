import { useEffect, useState } from 'react'
import { Button, StatusBadge } from '../../components/ui'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useCustomerQuery } from '../../hooks/useCustomerQuery'
import { writeBooking } from '../../services/bookings'

const endpoint = '/customer/restock-push'

function applicationKey(value) {
  const padded = value.padEnd(Math.ceil(value.length / 4) * 4, '=')
  return Uint8Array.from(atob(padded.replace(/-/g, '+').replace(/_/g, '/')), character => character.charCodeAt(0))
}

export function RestockPushSettings() {
  const { authorized } = useAuth()
  const { language, t } = useLanguage()
  const supported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
  const configuration = useCustomerQuery(supported ? '/restock-push' : null)
  const [registration, setRegistration] = useState(null)
  const [device, setDevice] = useState(null)
  const [enabled, setEnabled] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  useEffect(() => {
    if (!supported) return
    let active = true
    navigator.serviceWorker.ready.then(async worker => {
      const subscription = await worker.pushManager.getSubscription()
      const status = subscription && await authorized(token =>
        writeBooking(token, endpoint + '/status', { endpoint: subscription.endpoint }))
      if (active) {
        setRegistration(worker)
        setDevice(subscription)
        setEnabled(Boolean(status?.enabled))
      }
    }).catch(() => { if (active) setMessage('restockPushError') })
    return () => { active = false }
  }, [authorized, supported])

  async function toggle() {
    setBusy(true)
    setMessage('')
    try {
      if (enabled) {
        await authorized(token => writeBooking(token, endpoint, { endpoint: device.endpoint }, 'delete'))
        setEnabled(false)
        // The device is no longer registered with SmartRation, even if the browser rejects this cleanup.
        if (await device.unsubscribe().catch(() => false)) setDevice(null)
      } else {
        // Initiate the browser prompt directly from the tap, before any network request.
        const subscription = device || await registration.pushManager.subscribe({
          userVisibleOnly: true, applicationServerKey: applicationKey(configuration.data.public_key),
        })
        setDevice(subscription)
        const { endpoint: url, keys } = subscription.toJSON()
        await authorized(token => writeBooking(token, endpoint, { endpoint: url, keys, language }, 'put'))
        setEnabled(true)
      }
    } catch {
      setMessage(Notification.permission === 'denied' ? 'restockPushDenied' : 'restockPushError')
    } finally {
      setBusy(false)
    }
  }

  return <section className="grid justify-items-start gap-2 mb-4" aria-label={t('restockPushTitle')}>
    <h2>{t('restockPushTitle')}</h2>
    <p className="muted">{t('restockPushHint')}</p>
    {(!supported || configuration.status === 'failed' || configuration.data?.public_key === null) &&
      <p>{t('restockPushUnavailable')}</p>}
    {supported && (configuration.data?.public_key || enabled) && <>
      <StatusBadge tone={enabled ? 'success' : 'neutral'}>{t(enabled ? 'restockPushOn' : 'restockPushOff')}</StatusBadge>
      <Button type="button" variant="secondary" disabled={!registration || busy} onClick={toggle}>
        {t(enabled ? 'disableRestockPush' : 'enableRestockPush')}
      </Button>
    </>}
    {message && <p role="status">{t(message)}</p>}
  </section>
}
