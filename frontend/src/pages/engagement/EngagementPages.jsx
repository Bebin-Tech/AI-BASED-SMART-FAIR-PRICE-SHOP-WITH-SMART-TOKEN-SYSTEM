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

function RecordTime({ value }) {
  const { language } = useLanguage()
  const date = new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + 'Z')
  return <time dateTime={date.toISOString()}>{new Intl.DateTimeFormat(language === 'ta' ? 'ta-IN' : 'en-IN', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
  }).format(date)}</time>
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
    if (item.kind === 'complaint_updated') return `${root}/complaints/${item.target_id}`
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

function ComplaintStatus({ value }) {
  const { t } = useLanguage()
  return <StatusBadge tone={value === 'RESOLVED' ? 'success' : value === 'OPEN' ? 'attention' : 'neutral'}>
    {t(`complaint_${value}`)}
  </StatusBadge>
}

export function ComplaintsPage({ admin = false }) {
  const { t } = useLanguage()
  const [page, change] = useState(0)
  const [status, setStatus] = useState('')
  const query = new URLSearchParams({ limit, offset: page * limit })
  if (status) query.set('status', status)
  const list = useResourceQuery(`/${admin ? 'admin' : 'customer'}/complaints?${query}`, readBooking)
  return <Panel>
    <PageHeader title={t('complaints')}>{!admin && <ButtonLink variant="primary" to="new">{t('newComplaint')}</ButtonLink>}</PageHeader>
    <div className="operator-filters"><div>
      <label htmlFor="complaint-filter">{t('complaintStatus')}</label>
      <select id="complaint-filter" value={status} onChange={event => { setStatus(event.target.value); change(0) }}>
        <option value="">{t('allComplaintStatuses')}</option>
        {Object.keys(transitions).map(key => <option key={key} value={key}>{t(`complaint_${key}`)}</option>)}
      </select>
    </div></div>
    <LoadState resource={list} />
    {list.data && !list.data.items.length && <EmptyState>{t('noComplaints')}</EmptyState>}
    <ul className="service-records">{list.data?.items.map(item => <li key={item.id}>
      <div><h2><ButtonLink variant="record-link" to={item.id}>{item.subject}</ButtonLink></h2>
        <div className="record-meta">{item.shop_name}<RecordTime value={item.created_at} /></div></div>
      <ComplaintStatus value={item.status} />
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
    action.run('/customer/complaints', Object.fromEntries(new FormData(event.currentTarget)),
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
      <select id="complaint-category" required name="category">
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

function ReplyForm({ path, status, refresh }) {
  const { t } = useLanguage()
  const action = useWrite()
  function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    action.run(`${path}/responses`, Object.fromEntries(new FormData(form)), () => { form.reset(); refresh() })
  }
  return <form className="auth-form customer-form service-form" onSubmit={submit}>
    <label htmlFor="response-status">{t('complaintStatus')}</label>
    <select id="response-status" name="status" defaultValue={status}>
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
      <h2 className="section-top">{t('complaintResponses')}</h2>
      {!item.responses.length && <EmptyState>{t('noComplaintResponses')}</EmptyState>}
      <ol className="service-records">{item.responses.map(reply => <li key={reply.id}>
        <div><div className="record-meta"><ComplaintStatus value={reply.status} /><RecordTime value={reply.created_at} /></div>
          <p className="record-message">{reply.message}</p></div>
      </li>)}</ol>
      {admin && transitions[item.status].length > 0 && <ReplyForm key={item.status} path={path} status={item.status} refresh={resource.retry} />}
    </>}
  </Panel>
}
