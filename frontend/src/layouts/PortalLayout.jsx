import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { Button } from '../components/ui'
import { useAuth } from '../context/auth'
import { useLanguage } from '../context/language'
import { OperatorShopProvider } from '../context/operatorShop'
import { rolePaths, shopRoles } from '../routes/roles'
import { readBooking } from '../services/bookings'

function NotificationLink({ root }) {
  const { authorized } = useAuth()
  const { t } = useLanguage()
  const { pathname } = useLocation()
  const [count, setCount] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    function refresh() {
      authorized(token => readBooking(token, '/notifications/unread-count', controller.signal)).then(
        result => { if (!controller.signal.aborted && Number.isInteger(result?.count)) setCount(result.count) },
        () => {},
      )
    }
    refresh()
    const timer = window.setInterval(refresh, 30_000)
    window.addEventListener('notifications-read', refresh)
    return () => {
      controller.abort()
      window.clearInterval(timer)
      window.removeEventListener('notifications-read', refresh)
    }
  }, [authorized, pathname])
  return <Link className="secondary inbox-link" to={`${root}/notifications`}>
    {t('notifications')}{count > 0 && <span className="unread-count">{count > 99 ? '99+' : count}</span>}
  </Link>
}

export function PortalLayout() {
  const { session, signOut } = useAuth()
  const { t } = useLanguage()
  const { pathname } = useLocation()
  const [openAt, setOpenAt] = useState(null)
  const [pending, setPending] = useState(false)
  const [failed, setFailed] = useState(false)
  const { role } = session.account
  const root = rolePaths[role]
  const services = [['', 'portal']]
  const support = [['/account', 'account'], ['/notifications', 'notifications']]
  if (role !== 'SHOP_STAFF') support.push(['/complaints', 'complaints'])
  if (shopRoles.includes(role)) services.push(
    ['/shops', 'access'], ['/customers', 'shopCustomers'], ['/bookings', 'shopBookings'],
    ['/verify-token', 'verifyToken'], ['/queue', 'liveQueue'], ['/inventory', 'inventory'], ['/distributions', 'distributions'],
  )
  if (role === 'SHOP_ADMIN') services.push(['/booking-slots', 'manageSlots'], ['/forecast', 'demandForecast'])
  if (role === 'GOVERNMENT_ADMIN') services.push(['/status', 'status'], ['/commodities', 'commodityCatalog'], ['/wait-model', 'waitModel'])
  if (role === 'CUSTOMER') services.push(
    ['/profile', 'customerProfile'], ['/ration-card', 'rationCard'], ['/shops', 'findShops'],
    ['/entitlements', 'entitlements'], ['/bookings', 'bookings'], ['/distributions', 'distributions'],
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
      <header className="portal-header">
        <Link className="brand-home" to={root}><Brand /></Link>
        <div className="header-actions">
          <NotificationLink root={root} />
          <LanguageSwitch />
          <Button type="button" variant="secondary" disabled={pending} onClick={logout}>{t(pending ? 'signingOut' : 'signOut')}</Button>
        </div>
      </header>
      <aside className="sidebar">
        <div className="sidebar-heading">
          <p className="sidebar-role">{t(role)}</p>
          <Button className="nav-toggle" variant="secondary" aria-expanded={openAt === pathname}
            aria-controls="service-navigation" onClick={() => setOpenAt(openAt === pathname ? null : pathname)}>{t('navigationMenu')}</Button>
        </div>
        <nav id="service-navigation" data-open={openAt === pathname} aria-label={t('navigation')}>
          {[[services, 'serviceNavigation'], [support, 'accountNavigation']].map(([items, title]) => (
            <div className="nav-group" key={title}>
              <p>{t(title)}</p>
              {items.map(([suffix, label]) => <NavLink key={suffix} to={root + suffix} end={!suffix}
                onClick={() => setOpenAt(null)}>{t(label)}</NavLink>)}
            </div>
          ))}
        </nav>
      </aside>
      <div className="portal-body">
        <main className="portal-content" id="main">
          {failed && <p className="error" role="alert">{t('signOutError')}</p>}
          <OperatorShopProvider key={session.account.id}><Outlet /></OperatorShopProvider>
        </main>
      </div>
    </div>
  )
}
