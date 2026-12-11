import { useState } from 'react'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { downloadBookingReport, readBooking, writeBooking } from '../../services/bookings'
import { Link } from 'react-router-dom'
import { Panel, Button } from '../../components/ui'
import { LoadState } from '../customer/CustomerRecords'

const base = '/government'
const descriptions = {
  repeat_collection: 'An earlier distribution was recorded for the same ration card this month.',
  distribution_outlier: 'The distribution differs substantially from recent quantities for this commodity.',
  adjustment_outlier: 'The absolute stock adjustment differs substantially from recent adjustments for this commodity.',
}

function ShopReview({ shopId, audit }) {
  const { authorized } = useAuth()
  const path = base + '/shops/' + shopId + '/risk'
  const resource = useResourceQuery(path, readBooking)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(false)

  async function review(alert, decision) {
    setPending(true)
    setError(false)
    try {
      await authorized(token => writeBooking(token, [path, alert.kind, alert.id, decision].join('/'), {}))
    } catch {
      setError(true)
    } finally {
      resource.retry()
      audit.retry()
      setPending(false)
    }
  }

  return <>
    <LoadState resource={resource} />
    {error && <p role="alert">The review could not be recorded. Check the refreshed review status.</p>}
    {resource.data && <>
      <h2>Flags for human review</h2>
      <p>Flags indicate unusual activity. A reviewer decides whether to escalate or dismiss each flag.</p>
      {!resource.data.alerts.length && <p>No flags in the transactions scanned.</p>}
      <ul className="service-records">
        {resource.data.alerts.map(alert => <li key={alert.id}>
          <div>
            <strong>{new Date(alert.created_at).toLocaleString()}</strong>
            <p className="record-link">{alert.id}</p>
            {alert.reasons.map(reason => <p key={reason.code + (reason.commodity || '')}>
              {descriptions[reason.code]} {reason.commodity}
              {reason.samples && <> Observed {reason.amount}. Historical median {reason.median} from {reason.samples} records.</>}
            </p>)}
          </div>
          <div className="row-actions">
            {alert.review ? <p>{alert.review === 'fraud.escalated' ? 'Escalated' : 'Dismissed'}</p> : <>
              <Button type="button" variant="secondary" disabled={pending} onClick={() => review(alert, 'dismissed')}>Dismiss flag</Button>
              <Button type="button" disabled={pending} onClick={() => review(alert, 'escalated')}>Escalate flag</Button>
            </>}
          </div>
        </li>)}
      </ul>
      <h2>Recent stock movements</h2>
      <ul className="service-records">
        {resource.data.stock.map(row => <li key={row.id}><div>
          <strong>{row.kind} · {row.quantity}</strong> · Balance {row.balance}
          <p>{new Date(row.created_at).toLocaleString()}</p>
          <p className="record-link">Commodity {row.commodity_id} · Actor {row.actor_id}</p>
        </div></li>)}
      </ul>
    </>}
  </>
}

export function AuditPage() {
  const { t } = useLanguage()
  const directory = useResourceQuery(base + '/report-options', readBooking)
  const audit = useResourceQuery(base + '/audit', readBooking)
  const [shop, setShop] = useState('')
  return <div className="grid gap-6">
    <Panel>
      <h1>{t('audit')}</h1>
      <Link to="/portal/government/transparency">Approve public statistics</Link>
      <LoadState resource={directory} />
      {directory.data && <form className="auth-form customer-form">
        <label htmlFor="risk-shop">Ration shop</label>
        <select id="risk-shop" value={shop} onChange={event => setShop(event.target.value)}>
          <option value="">Choose a shop</option>
          {directory.data.shops.map(row => <option key={row.id} value={row.id}>{row.name} · {row.code}</option>)}
        </select>
      </form>}
      {shop && <ShopReview key={shop} shopId={shop} audit={audit} />}
    </Panel>
    <Panel>
      <h2>Recent audit events</h2>
      <AuditDownload />
      <LoadState resource={audit} />
      <ul className="service-records">
        {audit.data?.map(row => <li key={row.id}><div>
          <strong>{row.action}</strong> · {new Date(row.created_at).toLocaleString()}
          <p className="record-link">Actor {row.actor_id || 'System'} · Target {row.target_id || '—'}</p>
        </div></li>)}
      </ul>
    </Panel>
  </div>
}

function AuditDownload() {
  const { authorized } = useAuth()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function download(event) {
    event.preventDefault()
    const query = new URLSearchParams()
    for (const [key, value] of new FormData(event.currentTarget)) {
      if (value) query.set(key, value)
    }
    setPending(true)
    setError('')
    try {
      await authorized(token => downloadBookingReport(token, '/government/audit.csv?' + query, 'smartration-audit.csv'))
    } catch (failure) {
      setError(failure.response?.status === 422 ? 'Choose a shorter, ordered date range.' : 'Could not download the audit report.')
    } finally {
      setPending(false)
    }
  }
  return <form className="auth-form customer-form" onSubmit={download}>
    <p>Choose dates in India Standard Time. Leave both blank for the last 30 days.</p>
    <label htmlFor="audit-start">Start date</label><input type="date" id="audit-start" name="start" />
    <label htmlFor="audit-end">End date</label><input type="date" id="audit-end" name="end" />
    <Button disabled={pending}>Download audit CSV</Button>
    {error && <p role="alert">{error}</p>}
  </form>
}
