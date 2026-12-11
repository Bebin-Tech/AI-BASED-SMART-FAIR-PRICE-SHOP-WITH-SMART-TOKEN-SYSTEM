import { useState } from 'react'
import { Link } from 'react-router-dom'
import { DataTable } from '../../components/domain/ServiceComponents'
import { Button, Panel } from '../../components/ui'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { downloadBookingReport, readBooking } from '../../services/bookings'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { LoadState } from '../customer/CustomerRecords'
import boundaries from './tamil-nadu-districts.json'

const pageSize = 20
const normalize = name => name.toLowerCase().replace(/[^a-z]/g, '')
const aliases = {
  chengalpattu: 'chengalputtu', kanchipuram: 'kancheepuram', kanyakumari: 'kanniyakumari',
  nilgiris: 'thenilgiris', tiruvallur: 'thiruvallur', tiruvarur: 'thiruvarur', villupuram: 'viluppuram',
  thoothukudi: 'thoothukkudi', tirupattur: 'tirupathur',
}
const districtKey = name => aliases[normalize(name)] || normalize(name)

function DistrictMap({ districts, rows, selected, onSelect }) {
  const directory = new Map(districts.map(district => [districtKey(district.name), district]))
  const counts = new Map(rows.map(row => [districtKey(row.name), row.distributions]))
  const maximum = Math.max(1, ...counts.values())
  return <>
    <svg viewBox="0 0 500 580" aria-label="Tamil Nadu district map" className="mx-auto block w-full max-w-lg">
      {Object.entries(boundaries).map(([name, path]) => {
        const key = districtKey(name)
        const district = directory.get(key)
        const count = counts.get(key) || 0
        const active = !!district && district.id === selected
        const choose = () => onSelect(active ? '' : district.id)
        return <path key={name} d={path} fillRule="evenodd"
          fill={active ? '#134e4a' : district ? '#0f766e' : '#e5e7eb'}
          fillOpacity={active || !district ? 1 : 0.24 + 0.76 * Math.sqrt(count / maximum)}
          stroke={active ? '#111827' : '#ffffff'} strokeWidth={active ? 2 : 0.65}
          role={district ? 'button' : undefined} tabIndex={district ? 0 : undefined}
          aria-label={district ? district.name + ', ' + count + ' distributions' : undefined}
          aria-pressed={district ? active : undefined}
          onClick={district ? choose : undefined}
          onKeyDown={district ? event => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault()
              choose()
            }
          } : undefined}>
          <title>{name}{district ? ' · ' + count + ' distributions' : ''}</title>
        </path>
      })}
    </svg>
    <p className="muted">Darker districts recorded more distributions. Select a district to compare its shops.</p>
    <p><a href="https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/">District boundaries by geoBoundaries</a> · 2021 · <a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a></p>
  </>
}

function Paging({ page, more, onPage }) {
  return <div className="row-actions">
    <Button type="button" variant="secondary" disabled={!page} onClick={() => onPage(page - 1)}>Previous</Button>
    <Button type="button" variant="secondary" disabled={!more} onClick={() => onPage(page + 1)}>Next</Button>
  </div>
}

function ShopForecast({ shopId }) {
  const { authorized } = useAuth()
  const [page, setPage] = useState(0)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState(false)
  const resource = useResourceQuery('/shops/' + shopId + '/demand-forecast?limit=' + pageSize + '&offset=' + page * pageSize, readBooking)

  async function download() {
    setDownloading(true)
    setError(false)
    try {
      await authorized(token => downloadBookingReport(token, '/shops/' + shopId + '/demand-forecast.csv', 'stock-forecast.csv'))
    } catch {
      setError(true)
    } finally {
      setDownloading(false)
    }
  }

  return <>
    <LoadState resource={resource} />
    {!!resource.data && <>
      <p>Forecast month {resource.data.month.slice(0, 7)}. Next-month shortages assume no new deliveries.</p>
      <Button type="button" variant="secondary" disabled={downloading || !resource.data.items.length} onClick={download}>Download shortage CSV</Button>
      {error && <p role="alert">The forecast report could not be downloaded.</p>}
      {!resource.data.items.length && <p>No inventory is configured for this shop.</p>}
      {!!resource.data.items.length && <DataTable label="Commodity demand and stock shortages">
        <thead><tr>{['Commodity', 'Distributed', 'On hand', 'Estimated demand', 'This month’s shortage',
          'Suggested replenishment', 'Next month’s shortage'].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{resource.data.items.map(item => {
          const forecast = item.forecast
          const fmt = value => value == null ? '—' : Number(value).toLocaleString(undefined, { maximumFractionDigits: 3 }) + ' ' + item.commodity.unit
          return <tr key={item.commodity.id}>
            <th scope="row">{item.commodity.name}{!forecast && <small className="block">Insufficient history</small>}</th>
            {[item.distributed_this_month, item.on_hand, forecast?.monthly_demand, forecast?.shortage_quantity,
              forecast?.recommended_replenishment, forecast?.next_month_shortage_without_deliveries].map((value, index) => <td key={index}>{fmt(value)}</td>)}
          </tr>
        })}</tbody>
      </DataTable>}
      <Paging page={page} more={resource.data.has_more} onPage={setPage} />
    </>}
  </>
}

export default function GovernmentIntelligence() {
  const { t } = useLanguage()
  const [district, setDistrict] = useState('')
  const [shop, setShop] = useState('')
  const [page, setPage] = useState(0)
  const directory = useResourceQuery('/government/report-options', readBooking)
  const map = useResourceQuery('/government/overview?group=district&limit=100', readBooking)
  const shops = directory.data?.shops.filter(item => item.is_active && (!district || item.district_id === district)) || []
  const query = new URLSearchParams({ group: district ? 'shop' : 'district', limit: pageSize, offset: page * pageSize })
  if (district) query.set('district_id', district)
  const comparison = useResourceQuery('/government/overview?' + query, readBooking)

  function selectDistrict(id) {
    setDistrict(id)
    setShop('')
    setPage(0)
  }

  return <div className="government-dashboard">
    <Panel>
      <h1>{t('intelligence')}</h1>
      <Link to="/portal/government">Open detailed distribution reports</Link>
      <LoadState resource={directory} />
      <LoadState resource={map} />
      {directory.data && <>
        <div className="auth-form customer-form">
          <label htmlFor="intelligence-district">Comparison district</label>
          <select id="intelligence-district" value={district} onChange={event => selectDistrict(event.target.value)}>
            <option value="">All districts</option>
            {directory.data.districts.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
          </select>
        </div>
        {map.data && <DistrictMap districts={directory.data.districts} rows={map.data.items} selected={district} onSelect={selectDistrict} />}
        {map.data && <p className="muted">{map.data.start} to {map.data.end}</p>}
      </>}
    </Panel>
    <Panel>
      <h2>{district ? 'Shop comparison' : 'District comparison'}</h2>
      <LoadState resource={comparison} />
      {comparison.data && <>
        <p>{comparison.data.start} to {comparison.data.end}</p>
        {!comparison.data.items.length && <p>No matching records.</p>}
        {!!comparison.data.items.length && <DataTable label={district ? 'Shop comparison' : 'District comparison'}>
          <thead><tr>{['Name', 'Active shops', 'Bookings', 'Completed', 'Distributions', 'Low-stock items'].map(label =>
            <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{comparison.data.items.map(row => <tr key={row.code || row.name}>
            <th scope="row">{row.name}{row.code && <small className="block">{row.code}</small>}</th>
            <td>{row.active_shops}</td><td>{row.bookings}</td><td>{row.completed}</td>
            <td>{row.distributions}</td><td>{row.low_stock}</td>
          </tr>)}</tbody>
        </DataTable>}
        <Paging page={page} more={(page + 1) * pageSize < comparison.data.total_rows} onPage={setPage} />
      </>}
    </Panel>
    <Panel>
      <h2>Commodity demand and stock shortages</h2>
      <div className="auth-form customer-form">
        <label htmlFor="intelligence-shop">Forecast shop</label>
        <select id="intelligence-shop" value={shop} onChange={event => setShop(event.target.value)}>
          <option value="">Select a shop</option>
          {shops.map(row => <option value={row.id} key={row.id}>{row.name} · {row.code}</option>)}
        </select>
      </div>
      {shop && <ShopForecast key={shop} shopId={shop} />}
    </Panel>
  </div>
}
