import { ComplaintStatus, ComplaintTimeline, RecordTime } from '../../components/domain/ServiceRecords'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Button, ButtonLink, EmptyState, PageHeader, Panel, StatusBadge } from '../../components/ui'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { rolePaths } from '../../routes/roles'
import { readBooking, writeBooking } from '../../services/bookings'
import { LoadState } from '../customer/CustomerRecords'

const transitions = { OPEN: ['OPEN', 'IN_REVIEW', 'RESOLVED'], IN_REVIEW: ['IN_REVIEW', 'RESOLVED'],
  RESOLVED: ['RESOLVED', 'IN_REVIEW', 'CLOSED'], CLOSED: [] }
const categories = ['BOOKING', 'STOCK', 'SERVICE', 'OTHER']
const limit = 20

function useWrite() {
  const { authorized } = useAuth()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function run(path, data, success) {
    setPending(true)
    setError('')
    try {
      success(await authorized(token => writeBooking(token, path, data)))
    } catch (failure) {
      setError(failure.response?.status === 409 ? 'complaintConflict' : 'engagementError')
    } finally {
      setPending(false)
    }
  }
  return { pending, error, run }
}

function ResultError({ error }) {
  const { t } = useLanguage()
  return error && <p className="error" role="alert">{t(error)}</p>
}

function Pager({ page, change, more }) {
  const { t } = useLanguage()
  if (!page && !more) return null
  return <div className="pagination">
    <Button variant="secondary" disabled={!page} onClick={() => change(page - 1)}>{t('backPage')}</Button>
    <Button variant="secondary" disabled={!more} onClick={() => change(page + 1)}>{t('forwardPage')}</Button>
  </div>
}

export function NotificationsPage() {
  const { t } = useLanguage()
  const { session } = useAuth()
  const root = rolePaths[session.account.role]
  const [page, change] = useState(0)
  const inbox = useResourceQuery(`/notifications?limit=${limit}&offset=${page * limit}`, readBooking)
  const action = useWrite()
  function mark(path) {
    action.run(path, undefined, () => {
      inbox.retry()
      window.dispatchEvent(new Event('notifications-read'))
    })
  }
  function destination(item) {
    if (item.kind === 'publication_eligible') {
      const month = item.target_id.slice(-6)
      return `${root}/transparency?month=${month.slice(0, 4)}-${month.slice(4)}`
    }
    if (item.kind === 'complaint_updated') return `${root}/complaints/${item.target_id}`
    if (item.kind === 'restock_ready') return `${root}/shops/${item.target_id}`
    if (item.kind === 'distribution_completed') return `${root}/distributions/${item.target_id}`
    if (item.kind.startsWith('queue_')) return `${root}/bookings/${item.target_id}/queue`
    return `${root}/bookings`
  }
  return <Panel>
    <PageHeader title={t('notifications')}><div className="row-actions">
      <Button variant="secondary" onClick={inbox.retry}>{t('refreshInbox')}</Button>
      <Button variant="secondary" disabled={action.pending || !inbox.data?.items.length}
        onClick={() => mark('/notifications/read-all')}>{t('markAllRead')}</Button>
    </div></PageHeader>
    <LoadState resource={inbox} /><ResultError error={action.error} />
    {inbox.data && !inbox.data.items.length && <EmptyState>{t('emptyInbox')}</EmptyState>}
    <ul className="service-records">{inbox.data?.items.map(item => <li key={item.id}>
      <div><h2>{t(item.kind)}</h2><div className="record-meta">
        {item.kind === 'publication_eligible' && `${item.target_id.slice(-6, -2)}-${item.target_id.slice(-2)}`}
        <RecordTime value={item.created_at} />{!item.read_at && <StatusBadge tone="info">{t('unread')}</StatusBadge>}
      </div></div>
      <div className="row-actions"><ButtonLink to={destination(item)}>{t('viewRecord')}</ButtonLink>
        {!item.read_at && <Button variant="secondary" disabled={action.pending}
          onClick={() => mark(`/notifications/${item.id}/read`)}>{t('markRead')}</Button>}
      </div>
    </li>)}</ul>
    <Pager {...{ page, change }} more={inbox.data?.has_more} />
  </Panel>
}

export function ComplaintsPage({ admin = false }) {
  const { t } = useLanguage()
  const [page, change] = useState(0)
  const [status, setStatus] = useState('')
  const [escalated, setEscalated] = useState(false)
  const query = new URLSearchParams({ limit, offset: page * limit })
  if (status) query.set('status', status)
  if (escalated) query.set('escalated', 'true')
  const list = useResourceQuery(`/${admin ? 'admin' : 'customer'}/complaints?${query}`, readBooking)
  const analytics = useResourceQuery(admin ? '/admin/complaints/analytics' : null, readBooking)
  return <Panel>
    <PageHeader title={t('complaints')}>{!admin && <ButtonLink variant="primary" to="new">{t('newComplaint')}</ButtonLink>}</PageHeader>
    {admin && <details className="section-top">
      <summary>Resolution analytics</summary>
      <LoadState resource={analytics} />
      {analytics.data && <>
        <p>Last {analytics.data.window_days} days · Average time to first resolution: {analytics.data.average_first_resolution_hours ?? '—'} hours ({analytics.data.resolution_samples} resolved complaints)</p>
        <p>{analytics.data.escalated} overdue complaints across all dates</p>
        <ul className="service-records">
          {analytics.data.counts.map(row => <li key={row.category + row.status}>
            {t(`category_${row.category}`)} · {t(`complaint_${row.status}`)} · {row.total}
          </li>)}
        </ul>
      </>}
    </details>}
    <div className="operator-filters"><div>
      <label htmlFor="complaint-filter">{t('complaintStatus')}</label>
      <select id="complaint-filter" value={status} onChange={event => { setStatus(event.target.value); change(0) }}>
        <option value="">{t('allComplaintStatuses')}</option>
        {Object.keys(transitions).map(key => <option key={key} value={key}>{t(`complaint_${key}`)}</option>)}
      </select>
    </div>{admin && <label><input type="checkbox" checked={escalated}
      onChange={event => { setEscalated(event.target.checked); change(0) }} /> Overdue escalations only</label>}</div>
    <LoadState resource={list} />
    {list.data && !list.data.items.length && <EmptyState>{t('noComplaints')}</EmptyState>}
    <ul className="service-records">{list.data?.items.map(item => <li key={item.id}>
      <div><h2><ButtonLink variant="record-link" to={item.id}>{item.subject}</ButtonLink></h2>
        <div className="record-meta">{item.shop_name}<RecordTime value={item.created_at} /></div></div>
      <ComplaintStatus value={item.status} />
      {admin && item.escalated && <StatusBadge tone="attention">Escalated · overdue</StatusBadge>}
    </li>)}</ul>
    <Pager {...{ page, change }} more={list.data?.has_more} />
  </Panel>
}

export function SubmitComplaintPage() {
  const { t } = useLanguage()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState('')
  const shops = useResourceQuery(`/customer/shops?${new URLSearchParams({ q: search, limit: 50 })}`, readBooking)
  const action = useWrite()
  function submit(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    action.run('/customer/complaints', { ...data, category: data.category || null },
      item => navigate(`../${item.id}`, { relative: 'path' }))
  }
  return <Panel>
    <PageHeader title={t('newComplaint')}><ButtonLink to=".." relative="path">{t('complaints')}</ButtonLink></PageHeader>
    <form className="auth-form customer-form service-form" onSubmit={submit}>
      <label htmlFor="complaint-shop-search">{t('shopSearch')}</label>
      <input id="complaint-shop-search" type="search" maxLength={120} value={search}
        onChange={event => { setSearch(event.target.value); setSelected('') }} />
      <LoadState resource={shops} />
      <label htmlFor="complaint-shop">{t('complaintShop')}</label>
      <select id="complaint-shop" required name="shop_id" value={selected} onChange={event => setSelected(event.target.value)}>
        <option value="">{t('chooseComplaintShop')}</option>
        {shops.data?.items.map(shop => <option key={shop.id} value={shop.id}>{shop.name} · {shop.code}</option>)}
      </select>
      <label htmlFor="complaint-category">{t('complaintCategory')}</label>
      <select id="complaint-category" name="category">
        <option value="">Automatic categorization</option>
        {categories.map(key => <option key={key} value={key}>{t(`category_${key}`)}</option>)}
      </select>
      <label htmlFor="complaint-subject">{t('complaintSubject')}</label>
      <input id="complaint-subject" name="subject" required minLength={3} maxLength={120} />
      <label htmlFor="complaint-description">{t('complaintDescription')}</label>
      <textarea id="complaint-description" name="description" required minLength={3} maxLength={3000} rows={5} />
      <Button type="submit" disabled={action.pending || !selected}>{t('submitComplaint')}</Button>
      <ResultError error={action.error} />
    </form>
  </Panel>
}

function CategoryForm({ path, item, refresh }) {
  const { t } = useLanguage()
  const action = useWrite()
  const [category, setCategory] = useState(item.category)
  return <form className="auth-form customer-form service-form" onSubmit={event => {
    event.preventDefault()
    action.run(path + '/category', { category }, refresh)
  }}>
    <label htmlFor="override-category">Override category</label>
    <select id="override-category" value={category} onChange={event => setCategory(event.target.value)}>
      {categories.map(key => <option key={key} value={key}>{t(`category_${key}`)}</option>)}
    </select>
    <Button type="submit" variant="secondary" disabled={action.pending || category === item.category}>Save category</Button>
    <ResultError error={action.error} />
  </form>
}

function ReplyForm({ path, status, refresh }) {
  const { t } = useLanguage()
  const action = useWrite()
  const [nextStatus, setNextStatus] = useState(status)
  function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    action.run(`${path}/responses`, { status: nextStatus, message: new FormData(form).get('message') }, () => { form.reset(); refresh() })
  }
  return <form className="auth-form customer-form service-form" onSubmit={submit}>
    <label htmlFor="response-status">{t('complaintStatus')}</label>
    <select id="response-status" name="status" value={nextStatus} onChange={event => setNextStatus(event.target.value)}>
      {transitions[status].map(key => <option key={key} value={key}>{t(`complaint_${key}`)}</option>)}
    </select>
    <label htmlFor="response-message">{t('complaintResponse')}</label>
    <textarea id="response-message" name="message" required minLength={3} maxLength={3000} rows={4} />
    <Button type="submit" disabled={action.pending}>{t('sendComplaintResponse')}</Button>
    <ResultError error={action.error} />
  </form>
}

export function ComplaintDetailPage({ admin = false }) {
  const { t } = useLanguage()
  const { complaintId } = useParams()
  const path = `/${admin ? 'admin' : 'customer'}/complaints/${encodeURIComponent(complaintId)}`
  const resource = useResourceQuery(path, readBooking)
  const item = resource.data
  return <Panel>
    <PageHeader title={item?.subject || t('complaints')}><ButtonLink to=".." relative="path">{t('complaints')}</ButtonLink></PageHeader>
    <LoadState resource={resource} />
    {item && <>
      <div className="record-meta"><ComplaintStatus value={item.status} />{item.shop_name} · {t(`category_${item.category}`)} <RecordTime value={item.created_at} /></div>
      <p className="record-message">{item.description}</p>
      {admin && <>
        {item.escalated && <p><StatusBadge tone="attention">Escalated · overdue</StatusBadge></p>}
        <p>Original AI suggestion: {item.suggested_category ? t(`category_${item.suggested_category}`) : 'No suggestion recorded'}</p>
        <CategoryForm key={item.category} path={path} item={item} refresh={resource.retry} />
      </>}
      <ComplaintTimeline responses={item.responses} />
      {admin && transitions[item.status].length > 0 && <ReplyForm key={item.status} path={path} status={item.status} refresh={resource.retry} />}
    </>}
  </Panel>
}
