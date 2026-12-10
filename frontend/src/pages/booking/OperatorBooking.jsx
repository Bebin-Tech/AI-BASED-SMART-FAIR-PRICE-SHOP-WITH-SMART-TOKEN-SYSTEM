import { Button } from '../../components/ui'
import { useState } from 'react'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { OperatorShop } from '../../layouts/OperatorShop'
import { decodeQr, readBooking, writeBooking } from '../../services/bookings'
import { collectionDate, formatSlot } from '../../utils/bookingTimes'
import { LoadState } from '../customer/CustomerRecords'
import { bookingError } from './BookingPages'

function SlotEditor({ shopId }) {
  const { authorized } = useAuth()
  const { language, t } = useLanguage()
  const [day, setDay] = useState(collectionDate)
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState(null)
  const prefix = `/shops/${shopId}`
  const slots = useResourceQuery(day ? `${prefix}/booking-slots?date=${day}` : null, readBooking)

  async function submit(event, forLimit) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const payload = forLimit
      ? { daily_limit: Number(form.get('daily_limit')) }
      : { date: day, start: form.get('start'), end: form.get('end'), capacity: Number(form.get('capacity')) }
    setPending(true)
    setResult(null)
    try {
      await authorized(token => writeBooking(token,
        `${prefix}/${forLimit ? 'booking-limit' : 'booking-slots'}`, payload, forLimit ? 'put' : 'post',
      ))
      setResult({ message: 'saved', success: true })
      slots.retry()
    } catch (error) {
      setResult({ message: bookingError(error), success: false })
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="slot-editor">
      <div className="auth-form customer-form">
        <label htmlFor="slot-day">{t('collectionDate')}</label>
        <input id="slot-day" type="date" value={day} min={collectionDate()} max={collectionDate(30)}
          onChange={event => { setDay(event.target.value); setResult(null) }} />
      </div>
      {result && <p role={result.success ? 'status' : 'alert'} className={result.success ? 'save-status' : 'error'}>{t(result.message)}</p>}
      {day && <LoadState resource={slots} />}
      {slots.data && <>
        <p className="muted">{slots.data.shop_name}</p>
        <form className="auth-form customer-form" onSubmit={event => submit(event, true)} key={slots.data.daily_limit}>
          <label htmlFor="daily-limit">{t('dailyLimit')}</label>
          <input type="number" name="daily_limit" id="daily-limit" defaultValue={slots.data.daily_limit} min={1} max={10000} required />
          <Button variant="secondary" disabled={pending}>{t('saveLimit')}</Button>
        </form>
        <form className="auth-form customer-form" onSubmit={event => submit(event, false)}>
          <label htmlFor="slot-start">{t('slotStart')}</label>
          <input type="time" name="start" id="slot-start" required />
          <label htmlFor="slot-end">{t('slotEnd')}</label>
          <input type="time" name="end" id="slot-end" required />
          <label htmlFor="slot-capacity">{t('slotCapacity')}</label>
          <input type="number" name="capacity" id="slot-capacity" min={1} max={1000} required />
          <Button disabled={pending}>{t('addSlot')}</Button>
        </form>
        <ul className="shops-list">
          {slots.data.items.map(slot => <li className="shop-row" key={slot.id}>
            <span>{formatSlot(slot, language)}</span>
            <strong>{slot.available} / {slot.capacity}</strong>
          </li>)}
        </ul>
      </>}
    </div>
  )
}

export function ManageSlotsPage() {
  return <OperatorShop title="manageSlots">{shopId => <SlotEditor key={shopId} shopId={shopId} />}</OperatorShop>
}

export function VerifyForm({ shopId, onVerified }) {
  const { authorized } = useAuth()
  const { t } = useLanguage()
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState('')
  const [verified, setVerified] = useState(null)

  async function submit(event) {
    event.preventDefault()
    const file = new FormData(event.currentTarget).get('qr')
    setPending(true)
    setMessage('')
    setVerified(null)
    let code
    try {
      code = await decodeQr(file)
    } catch {
      code = null
    }
    if (!code) {
      setMessage('cannotReadQr')
      setPending(false)
      return
    }
    try {
      const result = await authorized(token => writeBooking(token, `/shops/${shopId}/tokens/verify`, { code }))
      setVerified(result)
      if (result) onVerified?.()
    } catch (error) {
      setMessage(bookingError(error))
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <form className="auth-form customer-form" aria-busy={pending} onSubmit={submit}>
        <label htmlFor="verify-qr-file">{t('qrImage')}</label>
        <input id="verify-qr-file" name="qr" type="file" accept="image/png,image/jpeg" required />
        <Button disabled={pending}>{t(pending ? 'working' : 'verifyToken')}</Button>
      </form>
      {message && <p className="error" role="alert">{t(message)}</p>}
      {verified && <p className="save-status" role="status">{t('verifiedToken')} <strong>{verified.token_number}</strong> · {t(verified.status)}</p>}
    </>
  )
}

export function VerifyTokenPage() {
  return <OperatorShop title="verifyToken">{shopId => <VerifyForm key={shopId} shopId={shopId} />}</OperatorShop>
}
