import { ButtonLink, StatusBadge } from '../components/ui'
import { useResourceQuery } from '../hooks/useCustomerQuery'
import { readBooking } from '../services/bookings'
import { Panel } from '../components/ui'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/auth'
import { useLanguage } from '../context/language'
import { rolePaths, shopRoles } from '../routes/roles'
import { checkShop, statusOf } from '../services/auth'

export function OverviewPage() {
  const { session } = useAuth()
  const { t } = useLanguage()
  const { account } = session
  const root = rolePaths[account.role]
  const customer = account.role === 'CUSTOMER'
  const bookings = useResourceQuery(customer ? '/customer/bookings?limit=20&offset=0' : null, readBooking)
  const active = bookings.data?.items?.find(item => ['BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING'].includes(item.status))
  return (
    <>
      <div className="overview-hero">
        <p className="hero-label">{t('portal')}</p>
        <h1>{t(account.role)}</h1>
        <p>{t(`${account.role}_detail`)}</p>
        {customer && <ButtonLink className="action-link" variant="accent" size="lg" to={`${root}/shops`}>{t('bookSlot')}</ButtonLink>}
      </div>
      <div className="portal-grid">
        {customer && active && <Panel>
          <StatusBadge status={active.status} /><h2>{active.token_number}</h2><p>{active.shop_name}</p>
          <Link className="action-link" to={`${root}/bookings/${active.id}/queue`}>{t('viewQueue')}</Link>
        </Panel>}
        {customer && <Panel><h2>{t('entitlements')}</h2>
          <Link className="action-link" to={`${root}/entitlements`}>{t('entitlements')}</Link>
        </Panel>}
        <Panel>
          <h2>{t('account')}</h2>
          <p className="account-identifier">{account.email || account.phone || t('noEmail')}</p>
          <Link className="action-link" to={`${root}/account`}>{t('account')}</Link>
        </Panel>
        {shopRoles.includes(account.role) && (
          <Panel>
            <h2>{t('access')}</h2>
            {account.shop_ids.length === 0 && <p className="muted">{t('noShops')}</p>}
            <Link className="action-link" to={`${root}/shops`}>{t('access')}</Link>
          </Panel>
        )}
        {account.role === 'GOVERNMENT_ADMIN' && (
          <Panel>
            <h2>{t('status')}</h2>
            <Link className="action-link" to={`${root}/status`}>{t('statusTitle')}</Link>
          </Panel>
        )}
      </div>
    </>
  )
}

export function AccountPage() {
  const { session: { account } } = useAuth()
  const { t } = useLanguage()
  return (
    <Panel>
      <h1>{t('account')}</h1>
      <dl className="account-details">
        <div><dt>{t('role')}</dt><dd>{t(account.role)}</dd></div>
        {account.email && <div><dt>{t('email')}</dt><dd>{account.email}</dd></div>}
        {account.phone && <div><dt>{t('phone')}</dt><dd>{account.phone}</dd></div>}
      </dl>
    </Panel>
  )
}

function ShopAccess({ shopId }) {
  const { authorized } = useAuth()
  const { t } = useLanguage()
  const [state, setState] = useState(null)

  async function verifyAccess() {
    setState('shopChecking')
    try {
      await authorized(token => checkShop(token, shopId))
      setState('shopAllowed')
    } catch (error) {
      setState([403, 404].includes(statusOf(error)) ? 'shopDenied' : 'unavailable')
    }
  }

  return (
    <li className="shop-row">
      <div><span className="muted">{t('shopId')}</span><div className="shop-id">{shopId}</div></div>
      <div>
        <button type="button" className="secondary" disabled={state === 'shopChecking'} onClick={verifyAccess}>
          {t('shopCheck')}
        </button>
        <p className="field-hint" role="status">{state && t(state)}</p>
      </div>
    </li>
  )
}

export function ShopsPage() {
  const { session: { account } } = useAuth()
  const { t } = useLanguage()

  return (
    <Panel>
      <h1>{t('access')}</h1>
      {account.shop_ids.length === 0 ? <p className="muted">{t('noShops')}</p> : (
        <ul className="shops-list">{account.shop_ids.map(shopId => <ShopAccess key={shopId} shopId={shopId} />)}</ul>
      )}
    </Panel>
  )
}
