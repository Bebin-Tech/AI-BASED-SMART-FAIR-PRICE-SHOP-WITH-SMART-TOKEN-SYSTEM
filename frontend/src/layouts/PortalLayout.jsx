import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { useAuth } from '../context/auth'
import { useLanguage } from '../context/language'
import { OperatorShopProvider } from '../context/operatorShop'
import { rolePaths, shopRoles } from '../routes/roles'

export function PortalLayout() {
  const { session, signOut } = useAuth()
  const { t } = useLanguage()
  const [pending, setPending] = useState(false)
  const [failed, setFailed] = useState(false)
  const { role } = session.account
  const root = rolePaths[role]
  const links = [[root, 'portal'], [`${root}/account`, 'account']]
  if (shopRoles.includes(role)) links.push(
    [`${root}/shops`, 'access'], [`${root}/customers`, 'shopCustomers'], [`${root}/bookings`, 'shopBookings'],
    [`${root}/verify-token`, 'verifyToken'], [`${root}/queue`, 'liveQueue'],
    [`${root}/inventory`, 'inventory'], [`${root}/distributions`, 'distributions'],
  )
  if (role === 'SHOP_ADMIN') links.push([`${root}/booking-slots`, 'manageSlots'], [`${root}/forecast`, 'demandForecast'])
  if (role === 'GOVERNMENT_ADMIN') links.push(
    [`${root}/status`, 'status'], [`${root}/commodities`, 'commodityCatalog'], [`${root}/wait-model`, 'waitModel'],
  )
  if (role === 'CUSTOMER') links.push(
    [`${root}/profile`, 'customerProfile'], [`${root}/ration-card`, 'rationCard'],
    [`${root}/shops`, 'findShops'], [`${root}/entitlements`, 'entitlements'], [`${root}/bookings`, 'bookings'],
    [`${root}/distributions`, 'distributions'],
  )

  async function logout() {
    setPending(true)
    setFailed(false)
    try {
      await signOut()
    } catch {
      setFailed(true)
      setPending(false)
    }
  }

  return (
    <div className="portal-shell">
      <a className="skip-link" href="#main">{t('skip')}</a>
      <aside className="sidebar">
        <Brand />
        <p className="sidebar-role">{t(role)}</p>
        <nav aria-label={t('navigation')}>
          {links.map(([url, label]) => <NavLink key={url} to={url} end={url === root}>{t(label)}</NavLink>)}
        </nav>
      </aside>
      <div className="portal-body">
        <header className="portal-header">
          <LanguageSwitch />
          <button type="button" className="secondary" disabled={pending} onClick={logout}>
            {t(pending ? 'signingOut' : 'signOut')}
          </button>
        </header>
        <main className="portal-content" id="main">
          {failed && <p className="error" role="alert">{t('signOutError')}</p>}
          <OperatorShopProvider key={session.account.id}><Outlet /></OperatorShopProvider>
        </main>
      </div>
    </div>
  )
}
