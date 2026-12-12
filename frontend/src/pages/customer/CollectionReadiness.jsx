import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Panel, StatusBadge } from '../../components/ui'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useCustomerQuery } from '../../hooks/useCustomerQuery'
import { writeBooking } from '../../services/bookings'
import { LoadState } from './CustomerRecords'

const tones = { readinessUnknown: 'neutral', readinessAvailable: 'success', readinessShort: 'attention' }

export function CollectionReadiness({ shopId }) {
  const { language, t } = useLanguage()
  const { authorized } = useAuth()
  const [pending, setPending] = useState('')
  const [message, setMessage] = useState('')
  const resource = useCustomerQuery(`/shops/${encodeURIComponent(shopId)}/collection-readiness`)
  const data = resource.data
  const format = new Intl.NumberFormat(language === 'ta' ? 'ta-IN' : 'en-IN', { maximumFractionDigits: 3 })
  const month = data && new Intl.DateTimeFormat(language === 'ta' ? 'ta-IN' : 'en-IN', {
    month: 'long', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(data.month))

  async function toggle(item) {
    setPending(item.commodity_id)
    setMessage('')
    try {
      await authorized(token => writeBooking(token, `/customer/shops/${shopId}/restock-alerts/${item.commodity_id}`,
        undefined, item.restock_alert ? 'delete' : 'put'))
      setMessage(item.restock_alert ? 'restockAlertCancelled' : 'restockAlertSet')
    } catch (error) {
      setMessage(error.response?.status === 409 ? 'restockAlertChanged' : 'restockAlertError')
    } finally {
      resource.retry()
      setPending('')
    }
  }

  return <Panel>
    <h2>{t('collectionReadiness')}</h2>
    <Link className="action-link" to="/portal/customer/restock-alerts">{t('myRestockAlerts')}</Link>
    <LoadState resource={resource} />
    {message && <p role="status">{t(message)}</p>}
    {data && !data.has_ration_card && <Link to="/portal/customer/ration-card">{t('readinessAddCard')}</Link>}
    {data?.has_ration_card && <>
      <p className="muted">{month} · {t('readinessSnapshot')}</p>
      {data.items.length === 0 && <p>{t('readinessNothingDue')}</p>}
      <ul className="service-records">
        {data.items.map(item => {
          const state = item.shop_quantity === null ? 'readinessUnknown'
            : Number(item.shop_quantity) >= Number(item.remaining_quantity) ? 'readinessAvailable' : 'readinessShort'
          return <li key={item.commodity_id}>
            <div>
              <h3>{language === 'ta' && item.name_ta ? item.name_ta : item.name}</h3>
              <p>{t('readinessRemaining')} {format.format(item.remaining_quantity)} {item.unit}</p>
              {item.shop_quantity !== null && <p>{t('readinessOnHand')} {format.format(item.shop_quantity)} {item.unit}</p>}
            </div>
            <div className="grid justify-items-start gap-2">
              <StatusBadge tone={tones[state]}>{t(state)}</StatusBadge>
              {(item.restock_alert || state !== 'readinessAvailable') &&
                <Button type="button" variant="secondary" disabled={Boolean(pending)} onClick={() => toggle(item)}>
                  {t(item.restock_alert ? 'cancelRestockAlert' : 'enableRestockAlert')}
                </Button>}
            </div>
          </li>
        })}
      </ul>
      <Button type="button" variant="secondary" onClick={resource.retry}>{t('refreshReadiness')}</Button>
    </>}
  </Panel>
}
