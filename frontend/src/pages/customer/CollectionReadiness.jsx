import { Link } from 'react-router-dom'
import { Button, Panel, StatusBadge } from '../../components/ui'
import { useLanguage } from '../../context/language'
import { useCustomerQuery } from '../../hooks/useCustomerQuery'
import { LoadState } from './CustomerRecords'

const tones = { readinessUnknown: 'neutral', readinessAvailable: 'success', readinessShort: 'attention' }

export function CollectionReadiness({ shopId }) {
  const { language, t } = useLanguage()
  const resource = useCustomerQuery(`/shops/${encodeURIComponent(shopId)}/collection-readiness`)
  const data = resource.data
  const format = new Intl.NumberFormat(language === 'ta' ? 'ta-IN' : 'en-IN', { maximumFractionDigits: 3 })
  const month = data && new Intl.DateTimeFormat(language === 'ta' ? 'ta-IN' : 'en-IN', {
    month: 'long', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(data.month))
  return <Panel>
    <h2>{t('collectionReadiness')}</h2>
    <LoadState resource={resource} />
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
            <StatusBadge tone={tones[state]}>{t(state)}</StatusBadge>
          </li>
        })}
      </ul>
      <Button type="button" variant="secondary" onClick={resource.retry}>{t('refreshReadiness')}</Button>
    </>}
  </Panel>
}
