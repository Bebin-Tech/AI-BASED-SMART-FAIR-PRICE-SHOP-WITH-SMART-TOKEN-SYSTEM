import { TokenQr } from '../../components/domain/TokenQr'
import { BookingStepper, SlotPicker, TokenTicket } from '../../components/domain/ServiceComponents'
import { Button, ConfirmDialog, Panel, Pagination } from '../../components/ui'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { downloadToken, readBooking, writeBooking } from '../../services/bookings'
import { collectionDate } from '../../utils/bookingTimes'
import { downloadCollectionCalendar } from '../../utils/collectionCalendar'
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
  const { t } = useLanguage()
  const navigate = useNavigate()
  const [day, setDay] = useState(collectionDate)
  const [selected, setSelected] = useState('')
  const [householdCard, setHouseholdCard] = useState('')
  const household = useResourceQuery(original ? null : '/customer/household', readBooking)
  const [waiting, setWaiting] = useState(false)
  const [error, setError] = useState('')
  const resource = useResourceQuery(day ? `/customer/shops/${shop.id}/slots?date=${day}` : null, readBooking)

  async function submit(event) {
    event.preventDefault()
    setWaiting(true)
    setError('')
    const path = original ? `${BASE}/${original.id}/reschedule` : BASE
    try {
      await authorized(token => writeBooking(token, path, {
        slot_id: selected, ...(householdCard ? { household_card_id: householdCard } : {}),
      }))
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
    <Panel>
      <h1>{t(original ? 'reschedule' : 'bookSlot')}</h1>
      <p className="muted">{shop.name}</p>
      {original && <p>{original.token_number}</p>}
      <BookingStepper step={selected ? 3 : day ? 2 : 1} />
      <form className="auth-form customer-form" onSubmit={submit} aria-busy={waiting}>
        {!!household.data?.delegated_cards?.length && <>
          <label htmlFor="collection-card">{t('collectionCard')}</label>
          <select id="collection-card" value={householdCard} onChange={event => setHouseholdCard(event.target.value)}>
            <option value="">{t('ownCard')}</option>
            {household.data.delegated_cards.map(card => <option key={card.id} value={card.id}>•••• {card.suffix}</option>)}
          </select>
        </>}
        <label htmlFor="booking-day">{t('collectionDate')}</label>
        <input id="booking-day" type="date" required value={day} min={collectionDate()} max={collectionDate(30)} onChange={event => {
          setDay(event.target.value)
          setSelected('')
          setError('')
        }} />
        {day && <LoadState resource={resource} />}
        {day && resource.data && (
          <SlotPicker items={resource.data.items} selected={selected} onSelect={setSelected} />
        )}
        {error && <p className="error" role="alert">{t(error)}</p>}
        {error === 'cardRequired' && <Link className="action-link" to="/portal/customer/ration-card">{t('rationCard')}</Link>}
        <Button variant="accent" loading={waiting} disabled={!selected || resource.status !== 'ready'}>
          {t(waiting ? 'working' : original ? 'reschedule' : 'bookSlot')}
        </Button>
      </form>
    </Panel>
  )
}

export function BookShopPage() {
  const { shopId } = useParams()
  const { t } = useLanguage()
  const resource = useResourceQuery(`/customer/shops/${encodeURIComponent(shopId)}`, readBooking)
  if (resource.data?.directory_only) return <Panel><h1>{t('bookSlot')}</h1><p>{t('officialShopSource')}</p></Panel>
  if (resource.data) return <BookingForm key={shopId} shop={resource.data} />
  return <Panel><h1>{t('bookSlot')}</h1><LoadState resource={resource} /></Panel>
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
    <Panel>
      <h1>{t('reschedule')}</h1>
      <LoadState resource={resource} />
      {resource.data && <p>{t('slotUnavailable')}</p>}
      <Link className="action-link" to="/portal/customer/bookings">{t('bookings')}</Link>
    </Panel>
  )
}

function BookingCard({ booking, refresh }) {
  const { authorized } = useAuth()
  const { t } = useLanguage()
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
    <TokenTicket booking={booking}>
      <div className="booking-actions">
        <Link className="secondary" to={`${booking.id}/queue`}>{t('viewQueue')}</Link>
        {['BOOKED', 'CONFIRMED'].includes(booking.status) && new Date(booking.ends_at).getTime() > Date.now() &&
          <Button type="button" variant="secondary" onClick={() => downloadCollectionCalendar(booking, t('calendarCollectionTitle'))}>
            {t('downloadCollectionCalendar')}
          </Button>}
        {booking.has_qr && <Button variant="secondary" disabled={pending} onClick={() => handle('download')}>{t('downloadQr')}</Button>}
        {booking.can_manage && <>
          <Link className="secondary" to={`${booking.id}/reschedule`}>{t('reschedule')}</Link>
          <ConfirmDialog open={confirm} onOpenChange={setConfirm} title={t('cancelBooking')}
            description={t('confirmCancel')} confirmLabel={t('confirmCancelAction')} pending={pending}
            onConfirm={() => handle('cancel')}
            trigger={<Button variant="secondary" type="button" disabled={pending}>{t('cancelBooking')}</Button>} />
        </>}
      </div>
      {booking.has_qr && <div className="ticket-qr"><TokenQr id={booking.id} /></div>}
      {error && <p className="error" role="alert">{t(error)}</p>}
    </TokenTicket>
  )
}

export function BookingsPage() {
  const { t } = useLanguage()
  const [page, setPage] = useState(0)
  const resource = useResourceQuery(`${BASE}?limit=20&offset=${page * 20}`, readBooking)
  return (
    <Panel>
      <h1>{t('bookings')}</h1>
      <Link className="action-link" to="/portal/customer/shops">{t('findShops')}</Link>
      <LoadState resource={resource} />
      {resource.data && <>
        {!resource.data.items.length && <p>{t('noBookings')}</p>}
        <div className="shop-grid">{resource.data.items.map(booking => <BookingCard key={booking.id} booking={booking} refresh={resource.retry} />)}</div>
        <Pagination page={page} hasMore={resource.data.has_more && page < 5000} onChange={setPage} />
      </>}
    </Panel>
  )
}
