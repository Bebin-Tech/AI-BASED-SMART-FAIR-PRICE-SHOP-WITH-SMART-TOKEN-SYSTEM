import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, Panel } from '../../components/ui'
import { Brand } from '../../components/Brand'
import { useAuth } from '../../context/auth'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { readBooking, writeBooking } from '../../services/bookings'
import { LoadState } from '../customer/CustomerRecords'
import { collectionDate } from '../../utils/bookingTimes'

function MonthlyCounts({ counts }) {
  return <dl className="quantity-list">
    <div><dt>Ration distributions</dt><dd>{counts.distributions.toLocaleString()}</dd></div>
    <div><dt>Participating shops</dt><dd>{counts.participating_shops?.toLocaleString() ?? 'Withheld'}</dd></div>
  </dl>
}

export function PublicTransparency() {
  const resource = useResourceQuery('/public/statistics', readBooking, { publicAccess: true })
  return <>
    <header className="public-header"><div className="header-content"><Link to="/"><Brand /></Link></div></header>
    <main className="portal-content mx-auto max-w-4xl">
      <Panel>
        <h1>Public distribution statistics</h1>
        <p>Approved monthly totals across SmartRation. Published counts are rounded down to the nearest five.</p>
        <LoadState resource={resource} />
        {resource.data?.length === 0 && <p>No statistics have been approved for publication.</p>}
        <ul className="service-records">
          {resource.data?.map(row => <li key={row.month}>
            <div><h2>{row.month.slice(0, 7)}</h2><MonthlyCounts counts={row} /></div>
          </li>)}
        </ul>
      </Panel>
    </main>
  </>
}

function Approval({ month }) {
  const { authorized } = useAuth()
  const path = '/government/transparency/' + month + '-01'
  const resource = useResourceQuery(path, readBooking)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function change(publish) {
    setPending(true)
    setError('')
    try {
      await authorized(token => writeBooking(token, path, publish ? resource.data.candidate : undefined, publish ? 'post' : 'delete'))
    } catch {
      setError('Could not update publication. Review the refreshed preview and try again.')
    } finally {
      resource.retry()
      setPending(false)
    }
  }
  return <>
    <LoadState resource={resource} />
    {resource.data?.published && <>
      <h2>Published snapshot</h2>
      <MonthlyCounts counts={resource.data.published} />
      <Button type="button" variant="secondary" disabled={pending} onClick={() => change(false)}>Withdraw publication</Button>
    </>}
    {resource.data?.candidate && !resource.data.published && <>
      <h2>Publication preview</h2>
      <MonthlyCounts counts={resource.data.candidate} />
      <Button type="button" disabled={pending} onClick={() => change(true)}>Approve and publish these totals</Button>
    </>}
    {resource.data?.withdrawn && <p>This month’s publication was withdrawn.</p>}
    {resource.data && !resource.data.withdrawn && !resource.data.candidate && !resource.data.published && <p>This month has fewer than ten distinct households with a recorded distribution.</p>}
    {error && <p role="alert">{error}</p>}
  </>
}

export function TransparencyApproval() {
  const [params, setParams] = useSearchParams()
  const selected = params.get('month') || ''
  const month = /^\d{4}-(0[1-9]|1[0-2])$/.test(selected) ? selected : ''
  const current = collectionDate().slice(0, 7)
  const previous = new Date(current + '-01T00:00:00Z')
  previous.setUTCMonth(previous.getUTCMonth() - 1)
  return <Panel>
    <h1>Approve public statistics</h1>
    <p>Only approved monthly totals are published. The preview suppresses small counts and excludes individual records.</p>
    <div className="auth-form customer-form">
      <label htmlFor="publication-month">Completed month</label>
      <input id="publication-month" type="month" max={previous.toISOString().slice(0, 7)}
        value={month} onChange={event => setParams(event.target.value ? { month: event.target.value } : {}, { replace: true })} />
    </div>
    {month && <Approval key={month} month={month} />}
    <Link to="/transparency">View the public dashboard</Link>
  </Panel>
}
