import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, EmptyState, Pagination, Panel, StatusBadge } from '../../components/ui'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useCustomerQuery } from '../../hooks/useCustomerQuery'
import { writeBooking } from '../../services/bookings'
import { LoadState } from './CustomerRecords'
import { RestockPushSettings } from './RestockPushSettings'

const PAGE_SIZE = 20

export function RestockAlertsPage() {
  const { authorized } = useAuth()
  const { language, t } = useLanguage()
  const [page, setPage] = useState(0)
  const [pending, setPending] = useState('')
  const [message, setMessage] = useState('')
  const alerts = useCustomerQuery(`/restock-alerts?limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`)
  const items = alerts.data?.items
  const monthFormat = new Intl.DateTimeFormat(language === 'ta' ? 'ta-IN' : 'en-IN', {
    month: 'long', year: 'numeric', timeZone: 'UTC',
  })

  async function cancel(alert) {
    setPending(alert.id)
    setMessage('')
    try {
      await authorized(token => writeBooking(token,
        `/customer/shops/${alert.shop_id}/restock-alerts/${alert.commodity_id}`, undefined, 'delete'))
      setMessage('restockAlertCancelled')
      if (page > 0 && items.length === 1) setPage(page - 1)
      else alerts.retry()
    } catch {
      setMessage('restockAlertError')
    } finally {
      setPending('')
    }
  }

  return <Panel>
    <h1>{t('myRestockAlerts')}</h1>
    <p className="muted">{t('myRestockAlertsHint')}</p>
    <RestockPushSettings />
    <LoadState resource={alerts} />
    {message && <p role="status">{t(message)}</p>}
    {items?.length === 0 && <EmptyState action={
      <Link className="action-link" to="/portal/customer/shops">{t('findShops')}</Link>
    }>{t('noRestockAlerts')}</EmptyState>}
    {items?.length > 0 && <ul className="service-records">
      {items.map(alert => {
        const item = (language === 'ta' && alert.commodity_name_ta) || alert.commodity_name
        return <li key={alert.id}>
          <div>
            <h2>{item}</h2>
            <p>{alert.shop_active ? <Link to={`/portal/customer/shops/${alert.shop_id}`}>{alert.shop_name}</Link>
              : alert.shop_name} · {alert.shop_code}</p>
            <p className="muted">{monthFormat.format(new Date(alert.month))}</p>
            {!alert.shop_active && <StatusBadge tone="attention">{t('restockShopUnavailable')}</StatusBadge>}
          </div>
          <Button type="button" variant="secondary" disabled={Boolean(pending)}
            aria-label={`${t('cancelRestockAlert')} · ${item} · ${alert.shop_name}`}
            onClick={() => cancel(alert)}>{t('cancelRestockAlert')}</Button>
        </li>
      })}
    </ul>}
    {items && <Pagination page={page} hasMore={alerts.data.has_more && page < 5000} onChange={setPage} />}
  </Panel>
}
