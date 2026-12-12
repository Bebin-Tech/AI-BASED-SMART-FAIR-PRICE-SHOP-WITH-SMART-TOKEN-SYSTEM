import { CalendarDays, ChartColumnIncreasing, ClipboardList, ClipboardPen, House, Menu, Package,
  ScanLine, Settings, Store, UserRound, UsersRound } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { Bell, CommandPalette, MobileBottomNav, OfflineBanner, ProfileMenu } from '../components/domain/PortalNavigation'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { Button, ConfirmDialog } from '../components/ui'
import { useAuth } from '../context/auth'
import { useLanguage } from '../context/language'
import { usePreferences } from '../context/preferences'
import { OperatorShopProvider } from '../context/operatorShop'
import { rolePaths, shopRoles } from '../routes/roles'
import { readBooking } from '../services/bookings'

const navIcons = {
  audit: ClipboardList,
  intelligence: ChartColumnIncreasing,
  rationAssistant: ClipboardList,
  familyMembers: UsersRound,
  portal: House, account: UserRound, notifications: Bell, complaints: ClipboardPen,
  access: Store, shopCustomers: UsersRound, shopBookings: CalendarDays, verifyToken: ScanLine,
  queueDisplay: ClipboardList, liveQueue: ClipboardList, inventory: Package, distributions: ClipboardList, manageSlots: CalendarDays,
  demandForecast: ChartColumnIncreasing, status: Settings, commodityCatalog: Package, waitModel: ChartColumnIncreasing,
  customerProfile: UserRound, rationCard: ClipboardList, findShops: Store, entitlements: Package, bookings: CalendarDays, rationWallet: Package,
  myRestockAlerts: Bell,
}

function NotificationLink({ root }) {
  const { authorized } = useAuth()
  const { t } = useLanguage()
  const { pathname } = useLocation()
  const [count, setCount] = useState(0)
  const { lowData } = usePreferences()
  useEffect(() => {
    const controller = new AbortController()
    function refresh() {
      if (lowData && document.hidden) return
      authorized(token => readBooking(token, '/notifications/unread-count', controller.signal)).then(
        result => { if (!controller.signal.aborted && Number.isInteger(result?.count)) setCount(result.count) },
        () => {},
      )
    }
    refresh()
    const timer = window.setInterval(refresh, lowData ? 120_000 : 30_000)
    if (lowData) document.addEventListener('visibilitychange', refresh)
    window.addEventListener('notifications-read', refresh)
    return () => {
      controller.abort()
      window.clearInterval(timer)
      window.removeEventListener('notifications-read', refresh)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [authorized, pathname, lowData])
  return <Link className="secondary inbox-link" to={`${root}/notifications`}>
    <Bell size={20} strokeWidth={1.75} aria-hidden="true" />{t('notifications')}{count > 0 && <span className="unread-count">{count > 99 ? '99+' : count}</span>}
  </Link>
}

export function PortalLayout() {
  const { session, signOut } = useAuth()
  const { t } = useLanguage()
  const { pathname } = useLocation()
  const [compact, setCompact] = useState(null)
  const prefersReducedMotion = useReducedMotion()
  const { lowData } = usePreferences()
  const reduced = prefersReducedMotion || lowData
  const [openAt, setOpenAt] = useState(null)
  const sidebar = useRef(null)
  const menuButton = useRef(null)
  const menuOpen = openAt === pathname
  useLayoutEffect(() => {
    if (window.matchMedia('(min-width: 769px)').matches) window.scrollTo({ top: 0 })
  }, [pathname])
  useEffect(() => {
    if (!menuOpen) return
    function dismiss(event) {
      if (event.type === 'keydown') {
        if (event.key !== 'Escape') return
        menuButton.current?.focus()
      } else if (sidebar.current?.contains(event.target)) return
      setOpenAt(null)
    }
    document.addEventListener('keydown', dismiss)
    document.addEventListener('pointerdown', dismiss)
    return () => {
      document.removeEventListener('keydown', dismiss)
      document.removeEventListener('pointerdown', dismiss)
    }
  }, [menuOpen])
  const [pending, setPending] = useState(false)
  const [failed, setFailed] = useState(false)
  const [confirmLogout, setConfirmLogout] = useState(false)
  const { role } = session.account
  const root = rolePaths[role]
  const customer = role === 'CUSTOMER'
  const services = [['', 'portal']]
  const support = [['/account', 'account'], ['/notifications', 'notifications']]
  if (role !== 'SHOP_STAFF') support.push(['/complaints', 'complaints'])
  if (shopRoles.includes(role)) services.push(
    ['/shops', 'access'], ['/customers', 'shopCustomers'], ['/bookings', 'shopBookings'],
    ['/verify-token', 'verifyToken'], ['/queue', 'liveQueue'], ['/queue-display', 'queueDisplay'], ['/inventory', 'inventory'], ['/distributions', 'distributions'],
  )
  if (role === 'SHOP_ADMIN') services.push(['/booking-slots', 'manageSlots'], ['/forecast', 'demandForecast'])
  if (role === 'GOVERNMENT_ADMIN') services.push(['/intelligence', 'intelligence'], ['/status', 'status'], ['/commodities', 'commodityCatalog'], ['/wait-model', 'waitModel'], ['/audit', 'audit'])
  if (role === 'CUSTOMER') services.push(
    ['/wallet', 'rationWallet'],
    ['/household', 'familyMembers'],
    ['/assistant', 'rationAssistant'],
    ['/profile', 'customerProfile'], ['/ration-card', 'rationCard'], ['/shops', 'findShops'],
    ['/restock-alerts', 'myRestockAlerts'],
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
    <div className="portal-shell" data-role={role} data-compact={compact ?? 'auto'}>
      <a className="skip-link" href="#main">{t('skip')}</a>
      <header className="portal-header">
        <Link className="brand-home" to={root}><Brand /></Link>
        <div className="header-actions">
          {!customer && role !== 'SHOP_STAFF' && <CommandPalette root={root} items={[...services, ...support]} />}
          <NotificationLink root={root} />
          <LanguageSwitch />
          <Link to="/preferences">{t('accessibilitySettings')}</Link>
          <ProfileMenu root={root} customer={customer} />
          <ConfirmDialog title={t('logoutConfirmTitle')} description={t('logoutConfirmDescription')}
            className="logout-confirmation"
            trigger={<Button type="button" variant="danger" className="logout-button">{t('signOut')}</Button>}
            confirmLabel={t(pending ? 'signingOut' : 'signOut')} cancelLabel={t('logoutCancel')}
            pending={pending} onConfirm={logout} open={confirmLogout} onOpenChange={open => {
              if (pending) return
              setConfirmLogout(open)
              setFailed(false)
            }}>
            {failed && <p className="error" role="alert">{t('signOutError')}</p>}
          </ConfirmDialog>
        </div>
      </header>
      <aside className="sidebar" ref={sidebar}>
        <div className="sidebar-heading">
          <p className="sidebar-role">{t(role)}</p>
          <Button type="button" variant="secondary" className="desktop-nav-toggle" aria-label={t('sidebarToggle')}
            aria-pressed={compact ?? undefined} onClick={() => setCompact(!(compact ?? (!customer && window.matchMedia('(max-width:1024px)').matches)))}><Menu size={18} strokeWidth={1.75} /></Button>
          <Button ref={menuButton} type="button" className="nav-toggle" variant="secondary" aria-expanded={menuOpen}
            aria-controls="service-navigation" onClick={() => setOpenAt(menuOpen ? null : pathname)}>
            <Menu size={18} strokeWidth={1.75} aria-hidden="true" />{t('navigationMenu')}
          </Button>
        </div>
        <nav id="service-navigation" data-open={menuOpen} aria-label={t('navigation')}>
          {[[services, 'serviceNavigation'], [support, 'accountNavigation']].map(([items, title]) => (
            <div className="nav-group" key={title}>
              <p>{t(title)}</p>
              {items.map(([suffix, label]) => {
                const Icon = navIcons[label]
                return <NavLink key={suffix} to={root + suffix} end={!suffix} title={t(label)}
                  aria-label={t(label)} onClick={() => setOpenAt(null)}>
                  <Icon size={20} strokeWidth={1.75} aria-hidden="true" /><span>{t(label)}</span>
                </NavLink>
              })}
            </div>
          ))}
        </nav>
      </aside>
      <div className="portal-body">
        <main className="portal-content" id="main" tabIndex={-1}>
          <OfflineBanner />
          <OperatorShopProvider key={session.account.id}>
            <motion.div initial={reduced ? false : { opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }} transition={{ duration: reduced ? 0 : 0.16, ease: 'easeOut' }}>
              <Outlet />
            </motion.div>
          </OperatorShopProvider>
        </main>
      </div>
      {customer && <MobileBottomNav root={root} pathname={pathname} />}
    </div>
  )
}
