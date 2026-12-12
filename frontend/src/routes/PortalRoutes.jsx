import { PublicQueueDisplay } from '../pages/queue/PublicQueueDisplay'
import { lazy, Suspense } from 'react'
import { Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { useAuth } from '../context/auth'
import { useLanguage } from '../context/language'
import { PortalLayout } from '../layouts/PortalLayout'
import { PublicLayout } from '../layouts/PublicLayout'
import { CredentialsPage } from '../pages/CredentialsPage'
import { PhonePage } from '../pages/PhonePage'
import { AccountPage, OverviewPage, ShopsPage } from '../pages/PortalPages'
import { ServiceStatus } from '../pages/ServiceStatus'
import { EntitlementsPage, ProfilePage, RationCardPage } from '../pages/customer/CustomerRecords'
import { ShopDetailsPage, ShopDiscoveryPage } from '../pages/customer/CustomerShops'
import { RestockAlertsPage } from '../pages/customer/RestockAlerts'
import { BookShopPage, BookingsPage, ReschedulePage } from '../pages/booking/BookingPages'
import { ManageSlotsPage, VerifyTokenPage } from '../pages/booking/OperatorBooking'
import { CustomerQueuePage, StaffQueuePage } from '../pages/queue/QueuePages'
import { WaitModelReport } from '../pages/queue/WaitEstimate'
import { ShopAdminDashboard, ShopStaffDashboard } from '../pages/operations/ShopDashboard'
import { ShopBookingsPage, ShopCustomersPage } from '../pages/operations/ShopRecords'
import { AllocateEntitlementsPage, CommodityCatalogPage, ShopInventoryPage } from '../pages/inventory/InventoryPages'
import { CommodityForecastPage, DemandForecastPage } from '../pages/inventory/DemandForecastPages'
import { CustomerDistributionsPage, ReceiptPage, RecordDistributionPage, ShopDistributionsPage } from '../pages/inventory/DistributionPages'
import { ComplaintDetailPage, ComplaintsPage, NotificationsPage, SubmitComplaintPage } from '../pages/engagement/EngagementPages'
import { rolePaths, shopRoles } from './roles'
import { AuditPage } from '../pages/government/AuditPage'
import { HouseholdPage } from '../pages/customer/HouseholdPage'
import { AssistantPage } from '../pages/customer/AssistantPage'
import { PreferencesPage } from '../pages/PreferencesPage'
import { PublicTransparency, TransparencyApproval } from '../pages/government/TransparencyPages'

const DesignSystem = import.meta.env.DEV ? lazy(() => import('../pages/DesignSystem')) : null
const GovernmentDashboard = lazy(() => import('../pages/government/GovernmentDashboard'))
const GovernmentIntelligence = lazy(() => import('../pages/government/GovernmentIntelligence'))

function MessagePage({ forbidden = false }) {
  const { session } = useAuth()
  const { t } = useLanguage()
  const home = rolePaths[session?.account.role]
  return (
    <section className="content-card message-card">
      <h1>{t(forbidden ? 'forbidden' : 'notFound')}</h1>
      {forbidden && <p className="muted">{t('forbiddenDetail')}</p>}
      <Link className="action-link" to={home || '/sign-in'}>{t(home ? 'returnPortal' : 'signIn')}</Link>
    </section>
  )
}

function PublicOnly() {
  const { session } = useAuth()
  const { state } = useLocation()
  const home = rolePaths[session?.account.role]
  if (!home) return <Outlet />
  const destination = state?.from
  const samePortal = destination === home || destination?.startsWith(`${home}/`)
  return <Navigate to={samePortal ? destination : home} replace />
}

function RoleGuard({ role }) {
  const { session } = useAuth()
  const { pathname } = useLocation()
  if (!session) return <Navigate to="/sign-in" state={{ from: pathname }} replace />
  if (session.account.role !== role) return <MessagePage forbidden />
  return <Outlet />
}

function Entry() {
  const { session } = useAuth()
  return <Navigate to={rolePaths[session?.account.role] || '/sign-in'} replace />
}

export function PortalRoutes() {
  const { status, retry } = useAuth()
  const { t } = useLanguage()

  const { pathname } = useLocation()
  if (pathname === '/preferences') return <PreferencesPage />
  if (pathname === '/transparency') return <PublicTransparency />
  if (DesignSystem && pathname === '/design-system') {
    return <Suspense fallback={<p role="status">{t('working')}</p>}><DesignSystem /></Suspense>
  }

  if (status !== 'ready') {
    return (
      <>
        <header className="public-header"><div className="header-content"><Brand /><LanguageSwitch /></div></header>
        <main className="content-card message-card">
          {status === 'checking' ? <h1 role="status">{t('checkingSession')}</h1> : (
            <>
              <h1 role="alert">{t('sessionError')}</h1>
              <button className="primary action-link" onClick={retry}>{t('retry')}</button>
            </>
          )}
        </main>
      </>
    )
  }

  return (
    <Routes>
      <Route path="/" element={<Entry />} />
      <Route element={<PublicOnly />}>
        <Route element={<PublicLayout />}>
          <Route path="/sign-in" element={<CredentialsPage key="sign-in" />} />
          <Route path="/register" element={<CredentialsPage key="register" registering />} />
          <Route path="/sign-in/phone" element={<PhonePage />} />
        </Route>
      </Route>
      <Route path="/status" element={<ServiceStatus standalone />} />
      <Route path="/assistant" element={<AssistantPage />} />
      {Object.entries(rolePaths).map(([role, path]) => (
        <Route path={path} key={role} element={<RoleGuard role={role} />}>
          <Route element={<PortalLayout key={role} />}>
            <Route index element={role === 'SHOP_ADMIN' ? <ShopAdminDashboard />
              : role === 'SHOP_STAFF' ? <ShopStaffDashboard />
                : role === 'GOVERNMENT_ADMIN' ? (
                  <Suspense fallback={<p role="status">{t('working')}</p>}><GovernmentDashboard /></Suspense>
                ) : <OverviewPage />} />
            <Route path="notifications" element={<NotificationsPage />} />
            {role === 'CUSTOMER' && <Route path="complaints/new" element={<SubmitComplaintPage />} />}
            {role !== 'SHOP_STAFF' && <>
              <Route path="complaints" element={<ComplaintsPage admin={role !== 'CUSTOMER'} />} />
              <Route path="complaints/:complaintId" element={<ComplaintDetailPage admin={role !== 'CUSTOMER'} />} />
            </>}
            <Route path="account" element={<AccountPage />} />
            {shopRoles.includes(role) && <Route path="shops" element={<ShopsPage />} />}
            {shopRoles.includes(role) && <Route path="verify-token" element={<VerifyTokenPage />} />}
            {shopRoles.includes(role) && <Route path="queue" element={<StaffQueuePage />} />}
            {shopRoles.includes(role) && <Route path="queue-display" element={<PublicQueueDisplay />} />}
            {shopRoles.includes(role) && (
              <>
                <Route path="customers" element={<ShopCustomersPage />} />
                <Route path="bookings" element={<ShopBookingsPage />} />
                <Route path="inventory" element={<ShopInventoryPage />} />
                <Route path="distributions" element={<ShopDistributionsPage />} />
                <Route path="distributions/:receiptId" element={<ReceiptPage />} />
                <Route path="shops/:shopId/distribution/:entryId" element={<RecordDistributionPage />} />
              </>
            )}
            {role === 'SHOP_ADMIN' && <Route path="booking-slots" element={<ManageSlotsPage />} />}
            {role === 'SHOP_ADMIN' && <Route path="forecast" element={<DemandForecastPage />} />}
            {role === 'SHOP_ADMIN' && <Route path="forecast/:shopId/:commodityId" element={<CommodityForecastPage />} />}
            {role === 'SHOP_ADMIN' && <Route path="shops/:shopId/customers/:customerId/allocations" element={<AllocateEntitlementsPage />} />}
            {role === 'CUSTOMER' && (
              <>
                <Route path="household" element={<HouseholdPage />} />
                <Route path="assistant" element={<AssistantPage personal />} />
                <Route path="wallet" element={<div className="grid gap-6">
                  <h1>{t('rationWallet')}</h1>
                  <EntitlementsPage embedded />
                  <CustomerDistributionsPage embedded />
                </div>} />
                <Route path="profile" element={<ProfilePage />} />
                <Route path="ration-card" element={<RationCardPage />} />
                <Route path="entitlements" element={<EntitlementsPage />} />
                <Route path="distributions" element={<CustomerDistributionsPage />} />
                <Route path="distributions/:receiptId" element={<ReceiptPage />} />
                <Route path="shops" element={<ShopDiscoveryPage />} />
                <Route path="restock-alerts" element={<RestockAlertsPage />} />
                <Route path="shops/:shopId" element={<ShopDetailsPage />} />
                <Route path="shops/:shopId/book" element={<BookShopPage />} />
                <Route path="bookings" element={<BookingsPage />} />
                <Route path="bookings/:tokenId/reschedule" element={<ReschedulePage />} />
                <Route path="bookings/:tokenId/queue" element={<CustomerQueuePage />} />
              </>
            )}
            {role === 'GOVERNMENT_ADMIN' && <Route path="status" element={<ServiceStatus />} />}
            {role === 'GOVERNMENT_ADMIN' && <Route path="commodities" element={<CommodityCatalogPage />} />}
            {role === 'GOVERNMENT_ADMIN' && <Route path="wait-model" element={<WaitModelReport />} />}
            {role === 'GOVERNMENT_ADMIN' && <Route path="audit" element={<AuditPage />} />}
            {role === 'GOVERNMENT_ADMIN' && <Route path="transparency" element={<TransparencyApproval />} />}
            {role === 'GOVERNMENT_ADMIN' && <Route path="intelligence" element={
              <Suspense fallback={<p role="status">{t('working')}</p>}><GovernmentIntelligence /></Suspense>
            } />}
            <Route path="*" element={<MessagePage />} />
          </Route>
        </Route>
      ))}
      <Route path="*" element={<MessagePage />} />
    </Routes>
  )
}
