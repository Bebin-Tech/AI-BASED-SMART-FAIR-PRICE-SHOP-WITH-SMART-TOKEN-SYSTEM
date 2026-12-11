import { ChartCard, FilterBar } from '../../components/ui/Foundations'
import { DataTable, StatCard } from '../../components/domain/ServiceComponents'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Button, ButtonLink, EmptyState, PageHeader, Panel } from '../../components/ui'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { usePreferences } from '../../context/preferences'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { downloadBookingReport, readBooking } from '../../services/bookings'
import { LoadState } from '../customer/CustomerRecords'

const pageSize = 20
const statuses = ['BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'NO_SHOW']
const rowMetrics = ['shops', 'active_shops', 'bookings', 'completed', 'pending', 'cancelled',
  'distributions', 'open_complaints', 'low_stock']
const defaultFilters = { start: '', end: '', district_id: '', shop_id: '', commodity_id: '', status: '', group: 'shop' }

function ReportFilters({ directory, onApply }) {
  const { t } = useLanguage()
  const defaultEnd = new Date(directory.today + 'T00:00:00Z')
  const defaultStart = new Date(defaultEnd)
  defaultStart.setUTCDate(defaultStart.getUTCDate() - 29)
  const initial = { ...defaultFilters, start: defaultStart.toISOString().slice(0, 10), end: directory.today }
  const [fields, setFields] = useState(initial)

  function change(event) {
    const { name, value } = event.target
    setFields(previous => ({ ...previous, [name]: value, ...(name === 'district_id' ? { shop_id: '' } : {}) }))
  }

  const shops = directory.shops.filter(shop => !fields.district_id || shop.district_id === fields.district_id)
  return <FilterBar onSubmit={event => { event.preventDefault(); onApply(fields) }}>
    <label>{t('governmentStart')}<input type="date" name="start" required value={fields.start} onChange={change} /></label>
    <label>{t('governmentEnd')}<input type="date" name="end" required min={fields.start} value={fields.end} onChange={change} /></label>
    <label>{t('district')}<select name="district_id" value={fields.district_id} onChange={change}>
      <option value="">{t('allDistricts')}</option>
      {directory.districts.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>
    <label>{t('governmentShop')}<select name="shop_id" value={fields.shop_id} onChange={change}>
      <option value="">{t('governmentAllShops')}</option>
      {shops.map(item => <option key={item.id} value={item.id}>{item.name} · {item.code}</option>)}
    </select></label>
    <label>{t('governmentCommodity')}<select name="commodity_id" value={fields.commodity_id} onChange={change}>
      <option value="">{t('governmentAllCommodities')}</option>
      {directory.commodities.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>
    <label>{t('governmentTokenStatus')}<select name="status" value={fields.status} onChange={change}>
      <option value="">{t('governmentAllStatuses')}</option>
      {statuses.map(status => <option key={status} value={status}>{t(status)}</option>)}
    </select></label>
    <label>{t('governmentGroup')}<select name="group" value={fields.group} onChange={change}>
      <option value="shop">{t('governmentByShop')}</option><option value="district">{t('governmentByDistrict')}</option>
    </select></label>
    <div className="row-actions">
      <Button type="submit">{t('governmentApply')}</Button>
      <Button type="button" variant="secondary" onClick={() => { setFields(initial); onApply(defaultFilters) }}>{t('governmentReset')}</Button>
    </div>
  </FilterBar>
}

function Measures({ values, number }) {
  const { t } = useLanguage()
  return <dl className="government-metrics">{values.map(([label, value]) => <StatCard key={label} label={t(label)} value={value === null ? null : number.format(value)} />)}</dl>
}

function Trends({ data, locale, number }) {
  const { t } = useLanguage()
  const { lowData } = usePreferences()
  const month = new Intl.DateTimeFormat(locale, { month: 'short', year: '2-digit', timeZone: 'UTC' })
  const history = data.map(point => ({ ...point, period: month.format(new Date(point.month)) }))
  return <ChartCard title={t('governmentMonthlyActivity')}>
    {!lowData && <div className="government-chart">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={history}>
          <CartesianGrid vertical={false} stroke="#d3dce6" />
          <XAxis dataKey="period" tick={{ fontSize: 11 }} />
          <YAxis allowDecimals={false} width={42} />
          <Tooltip formatter={value => number.format(value)} />
          <Legend />
          <Bar dataKey="bookings" fill="#1b527d" name={t('government_bookings')} isAnimationActive={false} />
          <Bar dataKey="distributions" fill="#18694f" name={t('government_distributions')} isAnimationActive={false} />
          <Bar dataKey="customers" fill="#ac6918" name={t('governmentCustomersWithBookings')} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>}
    <details open={lowData || undefined}><summary>{t('governmentChartData')}</summary>
      <div className="record-table"><table aria-label={t('governmentMonthlyActivity')}>
        <thead><tr><th scope="col">{t('governmentMonth')}</th><th scope="col">{t('government_bookings')}</th>
          <th scope="col">{t('government_distributions')}</th><th scope="col">{t('governmentCustomersWithBookings')}</th></tr></thead>
        <tbody>{history.map(item => <tr key={item.month}><th scope="row">{item.period}</th>
          <td>{number.format(item.bookings)}</td><td>{number.format(item.distributions)}</td><td>{number.format(item.customers)}</td></tr>)}</tbody>
      </table></div>
    </details>
  </ChartCard>
}

function Performance({ report, group, page, onPage, exportReport, exporting, error, number }) {
  const { t } = useLanguage()
  return <Panel>
    <div className="page-heading"><h2>{t(group === 'district' ? 'governmentByDistrict' : 'governmentByShop')}</h2>
      <div className="row-actions">
        <Button variant="secondary" disabled={exporting} onClick={() => exportReport('csv')}>{t('governmentCsv')}</Button>
        <Button variant="secondary" disabled={exporting} onClick={() => exportReport('pdf')}>{t('governmentPdf')}</Button>
      </div>
    </div>
    {error && <p role="alert" className="error">{t(error)}</p>}
    {!report.items.length ? <EmptyState>{t('governmentEmpty')}</EmptyState> : <>
      <DataTable label={t('governmentPerformance')} dense className="government-table">
        <thead><tr><th scope="col">{t(group === 'district' ? 'district' : 'governmentShop')}</th>
          {rowMetrics.map(key => <th key={key} scope="col">{t(`government_${key}`)}</th>)}</tr></thead>
        <tbody>{report.items.map(row => <tr key={row.code || row.district}>
          <th scope="row">{row.name}{row.code && <small className="muted">{row.code} · {row.district}</small>}</th>
          {rowMetrics.map(key => <td key={key}>{number.format(row[key])}</td>)}
        </tr>)}</tbody>
      </DataTable>
      <div className="pagination">
        <Button variant="secondary" disabled={page === 0} onClick={() => onPage(page - 1)}>{t('backPage')}</Button>
        <Button variant="secondary" disabled={(page + 1) * pageSize >= report.total_rows} onClick={() => onPage(page + 1)}>{t('forwardPage')}</Button>
      </div>
    </>}
  </Panel>
}

export default function GovernmentDashboard() {
  const { t, language } = useLanguage()
  const { authorized } = useAuth()
  const [filters, setFilters] = useState(defaultFilters)
  const [page, setPage] = useState(0)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState('')
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value))
  const directory = useResourceQuery('/government/report-options', readBooking)
  const resource = useResourceQuery(`/government/overview?${query}&limit=${pageSize}&offset=${page * pageSize}`, readBooking)
  const report = resource.data
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 3 })

  async function exportReport(format) {
    setExporting(true)
    setError('')
    try {
      await authorized(token => downloadBookingReport(token, `/government/reports/${format}?${query}`, `pds-${filters.group}-report.${format}`))
    } catch (failure) {
      setError(failure.response?.status === 422 ? 'governmentExportNarrow' : 'governmentExportFailed')
    } finally {
      setExporting(false)
    }
  }

  function apply(next) {
    const span = (Date.parse(next.end) - Date.parse(next.start)) / 86_400_000
    if (span >= 366 || span < 0) {
      setError('governmentDateRange')
      return
    }
    setError('')
    setPage(0)
    setFilters(next)
  }

  return <div className="government-dashboard">
    <Panel>
      <PageHeader title={t('GOVERNMENT_ADMIN')}><ButtonLink to="wait-model">{t('waitModel')}</ButtonLink></PageHeader>
      <LoadState resource={directory} />
      {directory.data && <ReportFilters directory={directory.data} onApply={apply} />}
      <p className="muted">{t('governmentFilterNote')}</p>
      {error === 'governmentDateRange' && <p className="error" role="alert">{t(error)}</p>}
      <LoadState resource={resource} />
      {report && <Measures number={number} values={[
        ['governmentCustomers', report.customers], ['government_shops', report.snapshot.shops],
        ['government_active_shops', report.snapshot.active_shops], ['governmentTodayBookings', report.todays_bookings],
        ['government_completed', report.snapshot.completed], ['government_distributions', report.snapshot.distributions], ['government_pending', report.snapshot.pending],
        ['government_cancelled', report.snapshot.cancelled], ['governmentWaiting', report.waiting],
        ['government_low_stock', report.snapshot.low_stock], ['government_open_complaints', report.snapshot.open_complaints],
      ]} />}
    </Panel>
    {report && <>
      <Trends data={report.trend} {...{ locale, number }} />
      <div className="government-insights">
        <Panel><h2>{t('governmentStock')}</h2>
          {report.stock.length ? <dl className="quantity-list">{report.stock.map(item => <div key={item.unit}>
            <dt>{item.unit}</dt><dd>{number.format(item.quantity)}</dd></div>)}</dl> : <EmptyState>{t('governmentEmpty')}</EmptyState>}
        </Panel>
        <Panel><h2>{t('governmentWait')}</h2>
          {report.observed_wait_minutes === null ? <EmptyState>{t('governmentNoWait')}</EmptyState>
            : <><p><strong>{number.format(report.observed_wait_minutes)} {t('minutes')}</strong></p>
              <p className="muted">{t('governmentWaitSamples')} {number.format(report.observed_wait_samples)}</p></>}
        </Panel>
      </div>
      <Performance report={report} group={filters.group} {...{ page, number, exporting, exportReport }}
        error={error === 'governmentDateRange' ? '' : error} onPage={setPage} />
    </>}
  </div>
}
