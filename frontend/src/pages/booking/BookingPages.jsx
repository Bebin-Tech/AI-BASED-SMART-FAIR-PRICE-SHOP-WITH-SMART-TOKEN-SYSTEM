import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { downloadToken, readBooking, writeBooking } from '../../services/bookings'
import { collectionDate, formatSlot } from '../../utils/bookingTimes'
import { LoadState } from '../customer/CustomerRecords'

const BASE = '/customer/bookings'

export function bookingError(error) {
  const detail = error.response?.data?.detail
  const translated = {
    'Register a ration card before booking': 'cardRequired',
    'An active booking already exists': 'activeBookingExists',
    'This slot or shop day is full': 'slotFull',
    'This slot no longer accepts bookings': 'slotUnavailable',
    'This booking can no longer be cancelled': 'slotUnavailable',
    'This booking can no longer be rescheduled': 'slotUnavailable',
    'This slot overlaps another slot': 'slotOverlap',
    'The new limit is below existing allocations': 'limitTooLow',
    'QR code is invalid or expired': 'invalidQr',
    'This token cannot be verified for collection': 'qrInactive',
    'Token not found at this shop': 'qrInactive',
  }
  if (typeof detail === 'string' && Object.hasOwn(translated, detail)) return translated[detail]
  if (error.response?.status === 422) return 'invalidDetails'
  if (error.response?.status === 409) return 'slotUnavailable'
  return 'unavailable'
}

function BookingForm({ shop, original }) {
  const { authorized } = useAuth()
  const { language, t } = useLanguage()
  const navigate = useNavigate()
  const [day, setDay] = useState(collectionDate)
  const [selected, setSelected] = useState('')
  const [waiting, setWaiting] = useState(false)
  const [error, setError] = useState('')
  const resource = useResourceQuery(day ? `/customer/shops/${shop.id}/slots?date=${day}` : null, readBooking)

  async function submit(event) {
    event.preventDefault()
    setWaiting(true)
    setError('')
    const path = original ? `${BASE}/${original.id}/reschedule` : BASE
    try {
      await authorized(token => writeBooking(token, path, { slot_id: selected }))
      navigate('/portal/customer/bookings', { replace: true })
    } catch (failure) {
      setError(bookingError(failure))
      setSelected('')
      resource.retry()
    } finally {
      setWaiting(false)
    }
  }

  return (
    <section className="content-card">
      <h1>{t(original ? 'reschedule' : 'bookSlot')}</h1>
      <p className="muted">{shop.name}</p>
      {original && <p>{original.token_number}</p>}
      <form className="auth-form customer-form" onSubmit={submit} aria-busy={waiting}>
        <label htmlFor="booking-day">{t('collectionDate')}</label>
        <input id="booking-day" type="date" required value={day} min={collectionDate()} max={collectionDate(30)} onChange={event => {
          setDay(event.target.value)
          setSelected('')
          setError('')
        }} />
        {day && <LoadState resource={resource} />}
        {day && resource.data && (
          <fieldset className="booking-options">
            <legend>{t('timeSlots')}</legend>
            {resource.data.items.length === 0 && <p className="muted">{t('noSlots')}</p>}
            {resource.data.items.map(slot => (
              <label className="slot-choice" key={slot.id}>
                <input type="radio" name="slot" value={slot.id} checked={selected === slot.id}
                  disabled={slot.available === 0} onChange={() => setSelected(slot.id)} />
                <span>{formatSlot(slot, language)} <small>{slot.available > 0 ? `${slot.available} ${t('placesAvailable')}` : t('slotUnavailable')}</small></span>
              </label>
            ))}
          </fieldset>
        )}
        {error && <p className="error" role="alert">{t(error)}</p>}
        {error === 'cardRequired' && <Link className="action-link" to="/portal/customer/ration-card">{t('rationCard')}</Link>}
        <button className="primary" disabled={!selected || waiting || resource.status !== 'ready'}>
          {t(waiting ? 'working' : original ? 'reschedule' : 'bookSlot')}
        </button>
      </form>
    </section>
  )
}

export function BookShopPage() {
  const { shopId } = useParams()
  const { t } = useLanguage()
  const resource = useResourceQuery(`/customer/shops/${encodeURIComponent(shopId)}`, readBooking)
  if (resource.data) return <BookingForm key={shopId} shop={resource.data} />
  return <section className="content-card"><h1>{t('bookSlot')}</h1><LoadState resource={resource} /></section>
}

export function ReschedulePage() {
  const { tokenId } = useParams()
  const { t } = useLanguage()
  const resource = useResourceQuery(`${BASE}/${encodeURIComponent(tokenId)}`, readBooking)
  if (resource.data?.can_manage) {
    const original = resource.data
    return <BookingForm key={original.id} shop={{ id: original.shop_id, name: original.shop_name }} original={original} />
  }
  return (
    <section className="content-card">
      <h1>{t('reschedule')}</h1>
      <LoadState resource={resource} />
      {resource.data && <p>{t('slotUnavailable')}</p>}
      <Link className="action-link" to="/portal/customer/bookings">{t('bookings')}</Link>
    </section>
  )
}

function BookingCard({ booking, refresh }) {
  const { authorized } = useAuth()
  const { language, t } = useLanguage()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [confirm, setConfirm] = useState(false)

  async function handle(action) {
    setPending(true)
    setError('')
    try {
      if (action === 'download') await authorized(token => downloadToken(token, booking))
      else {
        await authorized(token => writeBooking(token, `${BASE}/${booking.id}/cancel`))
        refresh()
      }
    } catch (failure) {
      setError(bookingError(failure))
    } finally {
      setPending(false)
      setConfirm(false)
    }
  }

  return (
    <article className="shop-card">
      <h2>{booking.token_number}</h2>
      <p>{booking.shop_name}</p>
      <p className="muted">{formatSlot(booking, language)}</p>
      <p><strong>{t(booking.status)}</strong></p>
      <div className="booking-actions">
        <Link className="secondary" to={`${booking.id}/queue`}>{t('viewQueue')}</Link>
        {booking.has_qr && <button className="secondary" disabled={pending} onClick={() => handle('download')}>{t('downloadQr')}</button>}
        {booking.can_manage && <>
          <Link className="secondary" to={`${booking.id}/reschedule`}>{t('reschedule')}</Link>
          <button className="secondary" disabled={pending} onClick={() => setConfirm(!confirm)}>{t('cancelBooking')}</button>
        </>}
      </div>
      {confirm && <div>
        <p>{t('confirmCancel')}</p>
        <button className="primary action-link" disabled={pending} onClick={() => handle('cancel')}>{t('confirmCancelAction')}</button>
      </div>}
      {error && <p className="error" role="alert">{t(error)}</p>}
    </article>
  )
}

export function BookingsPage() {
  const { t } = useLanguage()
  const [page, setPage] = useState(0)
  const resource = useResourceQuery(`${BASE}?limit=20&offset=${page * 20}`, readBooking)
  return (
    <section className="content-card">
      <h1>{t('bookings')}</h1>
      <Link className="action-link" to="/portal/customer/shops">{t('findShops')}</Link>
      <LoadState resource={resource} />
      {resource.data && <>
        {!resource.data.items.length && <p>{t('noBookings')}</p>}
        <div className="shop-grid">{resource.data.items.map(booking => <BookingCard key={booking.id} booking={booking} refresh={resource.retry} />)}</div>
        {(page > 0 || resource.data.has_more) && (
          <nav className="pagination" aria-label={t('pages')}>
            <button type="button" className="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>{t('previous')}</button>
            <button type="button" className="secondary" disabled={!resource.data.has_more || page >= 5000} onClick={() => setPage(page + 1)}>{t('next')}</button>
          </nav>
        )}
      </>}
    </section>
  )
}
