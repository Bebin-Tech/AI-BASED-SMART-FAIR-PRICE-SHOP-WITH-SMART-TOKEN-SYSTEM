import { Button } from '../../components/ui'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { OperatorShop } from '../../layouts/OperatorShop'
import { readBooking } from '../../services/bookings'
import { collectionDate, formatSlot } from '../../utils/bookingTimes'
import { LoadState } from '../customer/CustomerRecords'

const PAGE_SIZE = 20
const statuses = ['BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'NO_SHOW']

function Pagination({ page, setPage, more }) {
  const { t } = useLanguage()
  if (!page && !more) return null

  return (
    <nav className="pagination" aria-label={t('pages')}>
      <button type="button" className="secondary" disabled={!page} onClick={() => setPage(page - 1)}>{t('previous')}</button>
      <button type="button" className="secondary" disabled={!more || page >= 5000} onClick={() => setPage(page + 1)}>{t('next')}</button>
    </nav>
  )
}

function CustomerDirectory({ shopId }) {
  const { session } = useAuth()
  const { language, t } = useLanguage()
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const params = new URLSearchParams({ q: search, limit: PAGE_SIZE, offset: page * PAGE_SIZE })
  const resource = useResourceQuery(`/shops/${shopId}/customers?${params}`, readBooking)
  const administrator = session.account.role === 'SHOP_ADMIN'
  const date = new Intl.DateTimeFormat(language === 'ta' ? 'ta-IN' : 'en-IN', { dateStyle: 'medium', timeZone: 'UTC' })

  function submit(event) {
    event.preventDefault()
    setSearch(new FormData(event.currentTarget).get('query').trim())
    setPage(0)
  }

  return (
    <>
      <form className="operator-filters" onSubmit={submit}>
        <div>
          <label htmlFor="customer-search">{t(administrator ? 'adminCustomerSearch' : 'customerSearch')}</label>
          <input id="customer-search" name="query" type="search" maxLength={120} />
        </div>
        <Button>{t('search')}</Button>
      </form>
      <LoadState resource={resource} />
      {resource.data && !resource.data.items.length && <p role="status">{t('noShopCustomers')}</p>}
      {resource.data?.items.length > 0 && (
        <div className="record-table" role="region" tabIndex={0} aria-label={t('shopCustomers')}>
          <table>
            <thead><tr>
              <th scope="col">{t('customer')}</th><th scope="col">{t('rationCard')}</th>
              <th scope="col">{t('lastBooking')}</th><th scope="col">{t('bookingTotal')}</th>
              {administrator && <th scope="col">{t('contact')}</th>}
              {administrator && <th scope="col">{t('entitlements')}</th>}
            </tr></thead>
            <tbody>{resource.data.items.map(row => <tr key={row.id}>
              <th scope="row">{row.full_name || t('customer')}</th>
              <td>{row.masked_card || t('notListed')}</td>
              <td>{date.format(new Date(row.last_booking_date))}</td>
              <td>{row.booking_count}</td>
              {administrator && <td className="record-contact">
                {row.contact?.email || row.contact?.phone || row.contact?.locality || row.contact?.district ? (
                  <>
                    {row.contact.email && <span>{row.contact.email}</span>}
                    {row.contact.phone && <span>{row.contact.phone}</span>}
                    {[row.contact.locality, row.contact.district].some(Boolean) && (
                      <span>{[row.contact.locality, row.contact.district].filter(Boolean).join(' · ')}</span>
                    )}
                  </>
                ) : t('notListed')}
              </td>}
              {administrator && <td><Link to={`/portal/shop-admin/shops/${shopId}/customers/${row.id}/allocations`}>
                {t('manageEntitlements')}
              </Link></td>}
            </tr>)}</tbody>
          </table>
        </div>
      )}
      {resource.data && <Pagination page={page} setPage={setPage} more={resource.data.has_more} />}
    </>
  )
}

function ShopBookingList({ shopId }) {
  const { language, t } = useLanguage()
  const [date, setDate] = useState(collectionDate)
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(0)
  const params = new URLSearchParams({ date, limit: PAGE_SIZE, offset: page * PAGE_SIZE })
  if (status) params.set('status', status)
  const resource = useResourceQuery(date ? `/shops/${shopId}/bookings?${params}` : null, readBooking)

  return (
    <>
      <div className="operator-filters">
        <div>
          <label htmlFor="operator-booking-date">{t('collectionDate')}</label>
          <input id="operator-booking-date" type="date" value={date} onChange={event => {
            setDate(event.target.value)
            setPage(0)
          }} />
        </div>
        <div>
          <label htmlFor="operator-booking-status">{t('bookingStatus')}</label>
          <select id="operator-booking-status" value={status} onChange={event => {
            setStatus(event.target.value)
            setPage(0)
          }}>
            <option value="">{t('allStatuses')}</option>
            {statuses.map(value => <option key={value} value={value}>{t(value)}</option>)}
          </select>
        </div>
      </div>
      {!date && <p>{t('selectCollectionDate')}</p>}
      {date && <LoadState resource={resource} />}
      {date && resource.data && !resource.data.items.length && <p role="status">{t('noShopBookings')}</p>}
      {date && resource.data?.items.length > 0 && (
        <div className="record-table" role="region" tabIndex={0} aria-label={t('shopBookings')}>
          <table>
            <thead><tr>
              <th scope="col">{t('tokenNumber')}</th><th scope="col">{t('customer')}</th>
              <th scope="col">{t('rationCard')}</th><th scope="col">{t('collectionSlot')}</th>
              <th scope="col">{t('bookingStatus')}</th>
            </tr></thead>
            <tbody>{resource.data.items.map(row => <tr key={row.id}>
              <th scope="row">{row.token_number}</th>
              <td>{row.customer_name || t('customer')}</td>
              <td>{row.masked_card}</td>
              <td>{formatSlot(row, language)}</td>
              <td>{t(row.status)}</td>
            </tr>)}</tbody>
          </table>
        </div>
      )}
      {date && resource.data && <Pagination page={page} setPage={setPage} more={resource.data.has_more} />}
    </>
  )
}

export function ShopCustomersPage() {
  return <OperatorShop title="shopCustomers">{shopId => <CustomerDirectory key={shopId} shopId={shopId} />}</OperatorShop>
}

export function ShopBookingsPage() {
  return <OperatorShop title="shopBookings">{shopId => <ShopBookingList key={shopId} shopId={shopId} />}</OperatorShop>
}
