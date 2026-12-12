import { CalendarDays, Store } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { ButtonLink, EmptyState, StatusBadge } from '../ui'
import { useLanguage } from '../../context/language'
import { formatSlot } from '../../utils/bookingTimes'

export function TokenTicket({ booking, children }) {
  const { language } = useLanguage()
  return <article className="token-ticket">
    <header><StatusBadge status={booking.status} /><h2>{booking.token_number}</h2></header>
    <div className="ticket-details">
      <p><Store size={18} strokeWidth={1.75} aria-hidden="true" />{booking.shop_name}</p>
      <p><CalendarDays size={18} strokeWidth={1.75} aria-hidden="true" />{formatSlot(booking, language)}</p>
    </div>
    {children}
  </article>
}

export function SlotPicker({ items, selected, onSelect }) {
  const { language, t } = useLanguage()
  return <fieldset className="booking-options">
    <legend>{t('timeSlots')}</legend>
    {!items.length && <EmptyState>{t('noSlots')}</EmptyState>}
    <div className="civic-slot-grid">
      {items.map(slot => <label className="slot-choice" key={slot.id}>
        <input type="radio" name="slot" value={slot.id} checked={selected === slot.id}
          disabled={slot.available === 0} onChange={() => onSelect(slot.id)} />
        <span>{formatSlot(slot, language)}<small>
          {slot.available === 0 ? t('slotUnavailable') : `${slot.available} ${t('placesAvailable')}`}
          {slot.available > 0 && slot.available <= 2 && <StatusBadge tone="attention">{t('slotFilling')}</StatusBadge>}
          {slot.estimated_wait_minutes != null && <span className="block">
            {t('historicalSlotWait')} {slot.estimated_wait_minutes} {t('minutes')}
          </span>}
          {slot.recommended && <StatusBadge tone="success">{t('recommendedSlot')}</StatusBadge>}
        </small></span>
      </label>)}
    </div>
  </fieldset>
}

export function BookingStepper({ step }) {
  const { t } = useLanguage()
  const labels = ['bookingStepShop', 'bookingStepDate', 'bookingStepSlot', 'bookingStepReview', 'bookingStepConfirmed']
  return <ol className="booking-stepper" aria-label={t('bookingProgress')}>
    {labels.map((label, index) => <li key={label} aria-current={step === index ? 'step' : undefined}
      data-complete={index < step}>{t(label)}</li>)}
  </ol>
}

export function QueueTracker({ data }) {
  const { t } = useLanguage()
  const reduced = useReducedMotion()
  const own = data.own_token
  return <section className="queue-customer">
    <h2>{t('yourToken')}</h2>
    {!own ? <p>{t('notCheckedIn')}</p> : <>
      <p className="civic-token-line"><strong>{own.token_number}</strong><StatusBadge status={own.status} /></p>
      {data.position !== null && <div className="queue-position" role="status">
        <motion.p key={data.position} initial={reduced ? false : { opacity: .65, y: 3 }} animate={{ opacity: 1, y: 0 }}
          transition={{ duration: reduced ? 0 : .16 }}>{t('queuePosition')} <strong>{data.position}</strong></motion.p>
        {data.position > 0 && <p>{t('peopleAhead')} <strong>{data.position - 1}</strong></p>}
        {data.position > 0 && <progress className="civic-meter" aria-label={t('queuePosition')}
          max={Math.max(data.waiting_count, data.position)} value={Math.max(data.waiting_count, data.position) - data.position + 1} />}
      </div>}
      {own.delayed && <p>{t('delayedToken')}</p>}
    </>}
  </section>
}

export function EntitlementMeter({ item, format }) {
  const { t, language } = useLanguage()
  const name = language === 'ta' && item.name_ta ? item.name_ta : item.name
  const allocated = Number(item.allocated_quantity)
  return <article className="shop-card">
    <h2>{name}</h2>
    {allocated > 0 && <meter className="civic-meter" aria-label={`${name} · ${t('remaining')}`}
      min={0} max={allocated} value={Number(item.remaining_quantity)} />}
    <dl className="quantity-list">
      {['allocated', 'distributed', 'remaining'].map(label => (
        <div key={label}><dt>{t(label)}</dt><dd>{format(item[`${label}_quantity`], item.unit)}</dd></div>
      ))}
    </dl>
  </article>
}

export function StatCard({ label, value }) {
  return <div className="civic-stat"><dt>{label}</dt><dd>{value ?? '—'}</dd></div>
}

export function ShopCard({ shop, search }) {
  const { t, language } = useLanguage()
  return <article className="shop-card civic-shop">
    <div className="civic-shop-heading"><Store size={22} strokeWidth={1.75} aria-hidden="true" /><h2>{shop.name}</h2></div>
    <p className="muted">{[shop.locality, shop.district_name].filter(Boolean).join(' · ')}</p>
    <p><span className="muted">{t('shopCode')}</span> {shop.code}</p>
    {shop.directory_only && <p className="muted">{t('officialShopListing')}</p>}
    {Number.isFinite(shop.distance_km) && <p>
      {new Intl.NumberFormat(language === 'ta' ? 'ta-IN' : 'en-IN', { maximumFractionDigits: 2 }).format(shop.distance_km)} {t('distanceKm')}
    </p>}
    {shop.working_hours && <p><span className="muted">{t('workingHours')}</span> {shop.working_hours}</p>}
    <ButtonLink to={`${shop.id}${search}`}>{t('shopDetails')} <span className="sr-only">{shop.name}</span></ButtonLink>
  </article>
}

export function DataTable({ children, label, dense = false, className = '' }) {
  return <div className={`record-table civic-data-table ${className}`} data-dense={dense} tabIndex={0} role="region" aria-label={label}>
    <table aria-label={label}>{children}</table>
  </div>
}

export function StockLevelBar({ onHand, threshold, low }) {
  const { t } = useLanguage()
  const level = Number(onHand)
  const target = Number(threshold)
  return <div className="stock-level" data-low={low}>
    <StatusBadge tone={low ? 'attention' : 'success'}>{t(low ? 'lowStock' : 'inStock')}</StatusBadge>
    {target > 0 && <meter className="civic-meter" aria-label={t('onHand')} min={0}
      max={Math.max(target * 2, level)} low={target} optimum={Math.max(target * 2, level)} value={level} />}
  </div>
}
