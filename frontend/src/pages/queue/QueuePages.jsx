import { Panel } from '../../components/ui'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useLiveQueue } from '../../hooks/useLiveQueue'
import { writeBooking } from '../../services/bookings'
import { OperatorShop } from '../../layouts/OperatorShop'
import { WaitEstimate } from './WaitEstimate'
import { rolePaths } from '../../routes/roles'

function QueueConnection({ queue }) {
  const { t } = useLanguage()
  const label = {
    live: 'queueLive', connecting: 'queueConnecting', reconnecting: 'queueReconnecting', denied: 'queueDenied',
  }[queue.connection]
  return <p className={queue.failed ? 'error' : 'muted'} role={queue.failed ? 'alert' : 'status'}>{t(label)}</p>
}

function QueueSummary({ data }) {
  const { t } = useLanguage()
  return (
    <div className="queue-summary">
      <div><h2>{t('nowServing')}</h2><p>{data.serving?.token_number || t('counterIdle')}</p></div>
      <div><h2>{t('nextToken')}</h2><p>{data.next?.token_number || t('noWaitingTokens')}</p></div>
      <div><h2>{t('waitingCount')}</h2><p>{data.waiting_count}</p></div>
      <div><h2>{t('completedCount')}</h2><p>{data.completed_count}</p></div>
      <div><h2>{t('delayedCount')}</h2><p>{data.delayed_count}</p></div>
    </div>
  )
}

export function CustomerQueuePage() {
  const { tokenId } = useParams()
  const { t } = useLanguage()
  const id = encodeURIComponent(tokenId)
  const queue = useLiveQueue(`/customer/bookings/${id}/queue`, `/api/v1/ws/queues/bookings/${id}`)
  const data = queue.data
  return (
    <Panel>
      <h1>{t('liveQueue')}</h1>
      <QueueConnection queue={queue} />
      {data && (
        <>
          <p className="muted">{data.shop_name}</p>
          <div className="queue-customer">
            <h2>{t('yourToken')}</h2>
            {!data.own_token && <p>{t('notCheckedIn')}</p>}
            {data.own_token && (
              <>
                <p><strong>{data.own_token.token_number}</strong> · {t(data.own_token.status)}</p>
                {data.position !== null && <p role="status">{t('queuePosition')} <strong>{data.position}</strong></p>}
                {data.own_token.delayed && <p>{t('delayedToken')}</p>}
              </>
            )}
          </div>
          {data.position !== null && <WaitEstimate key={`${id}:${data.position}`} tokenId={id} />}
          <QueueSummary data={data} />
        </>
      )}
      <Link className="action-link" to="/portal/customer/bookings">{t('bookings')}</Link>
    </Panel>
  )
}

export function StaffQueue({ shopId, showShop = true }) {
  const { t } = useLanguage()
  const { authorized, session } = useAuth()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [confirmNoShow, setConfirmNoShow] = useState(null)
  const endpoint = `/shops/${shopId}/queue`
  const queue = useLiveQueue(endpoint, `/api/v1/ws/queues/shops/${shopId}`)
  const data = queue.data

  async function change(path, body) {
    setPending(true)
    setError('')
    try {
      const updated = await authorized(token => writeBooking(token, `${endpoint}/${path}`, body))
      if (updated) queue.update(updated)
      setConfirmNoShow(null)
    } catch (failure) {
      setError(failure.response?.status === 409 ? 'queueConflict' : 'unavailable')
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <QueueConnection queue={queue} />
      {data && <>
        {showShop && <p className="muted">{data.shop_name}</p>}
        <QueueSummary data={data} />
        <div className="booking-actions">
          <button type="button" className="primary" disabled={pending || !!data.serving || !data.waiting_count}
            onClick={() => change('call-next')}>{t('callNext')}</button>
          {data.serving && <>
            <Link className="primary" to={`${rolePaths[session.account.role]}/shops/${shopId}/distribution/${data.serving.id}`}>
              {t('recordDistribution')}
            </Link>
            <button type="button" className="secondary" disabled={pending}
              onClick={() => change(`${data.serving.id}/finish`, { disposition: 'COMPLETED' })}>{t('finishQueueService')}</button>
            <button type="button" className="secondary" disabled={pending}
              onClick={() => setConfirmNoShow(data.serving.id)}>{t('markNoShow')}</button>
          </>}
        </div>
        {confirmNoShow && confirmNoShow === data.serving?.id && (
          <div className="booking-actions">
            <button type="button" className="secondary" disabled={pending}
              onClick={() => setConfirmNoShow(null)}>{t('keepServing')}</button>
            <button type="button" className="primary" disabled={pending}
              onClick={() => change(`${confirmNoShow}/finish`, { disposition: 'NO_SHOW' })}>{t('confirmNoShow')}</button>
          </div>
        )}
        {error && <p role="alert" className="error">{t(error)}</p>}
        {data.waiting.length > 0 && (
          <ol className="shops-list">
            {data.waiting.map(entry => <li className="shop-row" key={entry.id}>
              <strong>{entry.token_number}</strong>
              <span className="muted">{t(entry.delayed ? 'delayedToken' : entry.status)}</span>
            </li>)}
          </ol>
        )}
      </>}
    </>
  )
}

export function StaffQueuePage() {
  return <OperatorShop title="liveQueue">{shopId => <StaffQueue key={shopId} shopId={shopId} />}</OperatorShop>
}
