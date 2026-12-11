import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Panel, Button } from '../../components/ui'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { readBooking, writeBooking } from '../../services/bookings'
import { LoadState } from './CustomerRecords'

const endpoint = '/customer/household'

function HouseholdRecords({ card }) {
  const resource = useResourceQuery(endpoint + '/' + card + '/records', readBooking)
  return <>
    <LoadState resource={resource} />
    {resource.data && <>
      <h2>Shared monthly entitlement</h2>
      <p>{resource.data.month}</p>
      <ul className="service-records">{resource.data.entitlements.map(row => <li key={row.commodity_id}>
        <div className="record-message">
          <strong>{row.commodity}</strong>
          <p>Allocated {row.allocated} · Collected {row.distributed} · Remaining {row.remaining} {row.unit}</p>
          {row.by_member.map(member => <p key={member.member_id}>{member.member_id} · {member.quantity} {row.unit}</p>)}
        </div>
      </li>)}</ul>
      <h2>Recent collections</h2>
      {!resource.data.collections.length && <p>No collections recorded.</p>}
      <ul className="service-records">{resource.data.collections.map(row => <li key={row.id}>
        <div className="record-message"><Link to={'../distributions/' + row.id}>{row.number}</Link>
          <p>{row.member_id} · {new Date(row.at).toLocaleString()}</p>
        </div>
      </li>)}</ul>
    </>}
  </>
}

export function HouseholdPage() {
  const { authorized } = useAuth()
  const { t } = useLanguage()
  const resource = useResourceQuery(endpoint, readBooking)
  const [member, setMember] = useState('')
  const [selected, setSelected] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const data = resource.data
  const card = selected || data?.owned_card || data?.delegated_cards[0]?.id

  async function change(id, action) {
    setPending(true)
    setError('')
    try {
      await authorized(token => writeBooking(token, endpoint + '/members/' + encodeURIComponent(id.trim()) + '/' + action, {}, 'put'))
      setMember('')
      resource.retry()
    } catch (failure) {
      setError(typeof failure.response?.data?.detail === 'string' ? failure.response.data.detail : 'Could not update the representative.')
    } finally {
      setPending(false)
    }
  }

  return <Panel>
    <h1>{t('familyMembers')}</h1>
    <LoadState resource={resource} />
    {data && <>
      <p className="record-link">Your account ID · {data.account_id}</p>
      {data.owned_card && <>
        <h2>Authorized representatives</h2>
        <form className="auth-form customer-form" onSubmit={event => { event.preventDefault(); change(member, 'grant') }}>
          <label htmlFor="member-id">Representative account ID</label>
          <input id="member-id" value={member} onChange={event => setMember(event.target.value)} required />
          <Button disabled={pending}>Authorize representative</Button>
        </form>
        {error && <p role="alert">{error}</p>}
        <ul className="service-records">{data.members.map(id => <li key={id}>
          <span className="record-link">{id}</span>
          <Button type="button" variant="secondary" disabled={pending} onClick={() => change(id, 'revoke')}>Revoke authorization</Button>
        </li>)}</ul>
      </>}
      {card && <>
        <div className="auth-form customer-form">
          <label htmlFor="household-card">{t('collectionCard')}</label>
          <select id="household-card" value={card} onChange={event => setSelected(event.target.value)}>
            {data.owned_card && <option value={data.owned_card}>{t('ownCard')}</option>}
            {data.delegated_cards.map(row => <option key={row.id} value={row.id}>•••• {row.suffix}</option>)}
          </select>
        </div>
        <HouseholdRecords key={card} card={card} />
      </>}
    </>}
  </Panel>
}
