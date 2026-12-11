import { DataTable } from '../../components/domain/ServiceComponents'
import { Button, Panel } from '../../components/ui'
import { lazy, Suspense, useState } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { usePreferences } from '../../context/preferences'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { OperatorShop } from '../../layouts/OperatorShop'
import { readBooking } from '../../services/bookings'
import { downloadForecast } from '../../services/demand'
import { LoadState } from '../customer/CustomerRecords'
import { commodityName, InventoryPager, quantityText } from './InventoryShared'

const StockHistoryChart = lazy(() => import('./StockHistoryChart'))
const ROOT = '/portal/shop-admin/forecast'

function Month({ value, abbreviated = false }) {
  const { language } = useLanguage()
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  return new Intl.DateTimeFormat(locale, {
    month: abbreviated ? 'short' : 'long', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(value))
}

function ForecastLabel({ row }) {
  const { t } = useLanguage()
  if (!row.forecast) return <span className="forecast-state">{t('insufficientDemandHistory')}</span>
  return Number(row.forecast.shortage_quantity) > 0
    ? <span className="forecast-state forecast-shortage">{t('shortageProjected')}</span>
    : <span className="forecast-state forecast-covered">{t('demandCovered')}</span>
}

function ForecastList({ shopId }) {
  const { language, t } = useLanguage()
  const { authorized } = useAuth()
  const [params, setParams] = useSearchParams()
  const { search } = useLocation()
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState(false)
  const q = (params.get('q') || '').slice(0, 120)
  const rawPage = Number(params.get('page'))
  const page = Number.isInteger(rawPage) && rawPage >= 0 && rawPage <= 5000 ? rawPage : 0
  const query = new URLSearchParams({ q, limit: 20, offset: page * 20 })
  const resource = useResourceQuery(`/shops/${shopId}/demand-forecast?${query}`, readBooking)
  const data = resource.data

  function apply(term, offsetPage = 0) {
    const next = new URLSearchParams()
    if (term) next.set('q', term)
    if (offsetPage) next.set('page', offsetPage)
    setParams(next)
  }

  function submit(event) {
    event.preventDefault()
    apply(new FormData(event.currentTarget).get('q').trim())
  }

  async function download() {
    setDownloading(true)
    setDownloadError(false)
    try {
      await authorized(token => downloadForecast(token, shopId, q))
    } catch {
      setDownloadError(true)
    } finally {
      setDownloading(false)
    }
  }

  return (
    <>
      <p className="muted">{t('forecastBasis')}</p>
      <div className="forecast-toolbar">
        <form className="operator-filters" onSubmit={submit}>
          <div>
            <label htmlFor="forecast-search">{t('findCommodity')}</label>
            <input id="forecast-search" name="q" type="search" maxLength={120} defaultValue={q} key={q} />
          </div>
          <Button variant="secondary" type="submit">{t('search')}</Button>
        </form>
        <Button variant="secondary" type="button" onClick={download} disabled={downloading || !data?.items.length}>
          {t(downloading ? 'working' : 'downloadForecast')}
        </Button>
      </div>
      {downloadError && <p className="error" role="alert">{t('unavailable')}</p>}
      <LoadState resource={resource} />
      {data && <p><strong>{data.shop_name}</strong> · <Month value={data.month} /></p>}
      {data && !data.items.length && <p role="status">{t('noForecastCommodities')}</p>}
      {!!data?.items.length && (
        <DataTable label={t('demandForecast')} dense className="forecast-table">
            <thead><tr>
              <th scope="col">{t('commodity')}</th><th scope="col">{t('onHand')}</th>
              <th scope="col">{t('distributedThisMonth')}</th><th scope="col">{t('remainingDemand')}</th>
              <th scope="col">{t('projectedShortage')}</th><th scope="col">{t('recommendedReplenishment')}</th>
            </tr></thead>
            <tbody>{data.items.map(row => {
              const fmt = value => value === undefined ? '—' : quantityText(value, row.commodity.unit, language, t)
              return (
                <tr key={row.commodity.id}>
                  <th scope="row">
                    <Link to={`${ROOT}/${shopId}/${row.commodity.id}${search}`}>{commodityName(row.commodity, language)}</Link>
                    <ForecastLabel row={row} />
                  </th>
                  <td>{fmt(row.on_hand)}{row.low_stock && <strong className="forecast-state forecast-shortage">{t('lowStock')}</strong>}</td>
                  <td>{fmt(row.distributed_this_month)}</td>
                  <td>{fmt(row.forecast?.expected_remaining)}</td>
                  <td>{fmt(row.forecast?.shortage_quantity)}</td>
                  <td>{fmt(row.forecast?.recommended_replenishment)}</td>
                </tr>
              )
            })}</tbody>
          </DataTable>
      )}
      {data && <InventoryPager page={page} setPage={next => apply(q, next)} more={data.has_more} />}
    </>
  )
}

function CommodityProjection({ row }) {
  const { t, language } = useLanguage()
  const projection = row.forecast
  const format = value => quantityText(value, row.commodity.unit, language, t)
  const metrics = [
    ['onHand', row.on_hand], ['stockThreshold', row.low_stock_level], ['distributedThisMonth', row.distributed_this_month],
    ...(projection ? [
      ['estimatedMonthlyDemand', projection.monthly_demand], ['remainingDemand', projection.expected_remaining],
      ['projectedShortage', projection.shortage_quantity], ['recommendedReplenishment', projection.recommended_replenishment],
      ['estimatedNextMonthDemand', projection.next_month_demand],
      ['nextMonthShortageWithoutDeliveries', projection.next_month_shortage_without_deliveries],
    ] : []),
  ]
  return (
    <>
      <ForecastLabel row={row} />
      {row.low_stock && <p className="forecast-state forecast-shortage">{t('lowStock')}</p>}
      <dl className="forecast-metrics">
        {metrics.filter(([, value]) => value != null).map(([label, value]) => (
          <div key={label}><dt>{t(label)}</dt><dd>{format(value)}</dd></div>
        ))}
      </dl>
      {!projection ? <p className="muted">{t('forecastHistoryRequirement')}</p> : (
        <p className="muted">
          {t(projection.method === 'ridge_trend' ? 'ridgeForecast' : 'recentAverage')}
          {' · '}{projection.months_used} {t('completedHistoryMonths')}
          {projection.mae !== null && (
            <> · {t('forecastValidationMae')} {format(projection.mae)} ({projection.validation_months} {t('completedHistoryMonths')})</>
          )}
        </p>
      )}
    </>
  )
}

function StockUtilization({ history, unit }) {
  const { t, language } = useLanguage()
  const { lowData } = usePreferences()
  const format = value => quantityText(value, unit, language, t)
  return (
    <section aria-labelledby="stock-utilization-title">
      <h2 className="section-top" id="stock-utilization-title">{t('monthlyUtilization')}</h2>
      {!history.length ? <p>{t('noStockHistory')}</p> : (
        <>
          {!lowData && <Suspense fallback={<p role="status">{t('working')}</p>}>
            <StockHistoryChart history={history} unit={unit} />
          </Suspense>}
          <DataTable label={t('monthlyUtilization')} dense>
              <thead><tr><th scope="col">{t('calendarMonth')}</th><th scope="col">{t('openingStock')}</th>
                <th scope="col">{t('INCOMING')}</th><th scope="col">{t('ADJUSTMENT')}</th>
                <th scope="col">{t('distributed')}</th><th scope="col">{t('closingStock')}</th>
                <th scope="col">{t('utilizationRate')}</th>
              </tr></thead>
              <tbody>{history.map(row => <tr key={row.month}>
                <th scope="row"><Month value={row.month} abbreviated /></th>
                <td>{format(row.opening)}</td><td>{format(row.received)}</td><td>{format(row.adjustments)}</td>
                <td>{format(row.distributed)}</td><td>{format(row.closing)}</td>
                <td>{row.utilization_percent !== null ? `${Number(row.utilization_percent)}%` : '—'}</td>
              </tr>)}</tbody>
            </DataTable>
        </>
      )}
    </section>
  )
}

export function DemandForecastPage() {
  return <OperatorShop title="demandForecast">{shop => <ForecastList key={shop} shopId={shop} />}</OperatorShop>
}

export function CommodityForecastPage() {
  const { shopId, commodityId } = useParams()
  const { language, t } = useLanguage()
  const { search } = useLocation()
  const resource = useResourceQuery(
    `/shops/${encodeURIComponent(shopId)}/demand-forecast/${encodeURIComponent(commodityId)}`, readBooking,
  )
  const data = resource.data

  return (
    <Panel>
      <h1>{data ? commodityName(data.item.commodity, language) : t('demandForecast')}</h1>
      <Link className="action-link" to={`${ROOT}${search}`}>{t('demandForecast')}</Link>
      <LoadState resource={resource} />
      {data && <>
        <p className="muted">{data.shop_name} · <Month value={data.month} /></p>
        <CommodityProjection row={data.item} />
        <StockUtilization history={data.history} unit={data.item.commodity.unit} />
      </>}
    </Panel>
  )
}
