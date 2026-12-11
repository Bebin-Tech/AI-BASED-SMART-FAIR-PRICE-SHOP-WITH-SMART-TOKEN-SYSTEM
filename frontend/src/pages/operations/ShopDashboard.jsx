import { StatCard } from '../../components/domain/ServiceComponents'
import { Panel } from '../../components/ui'
import { Link } from 'react-router-dom'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { OperatorShop } from '../../layouts/OperatorShop'
import { readBooking } from '../../services/bookings'
import { VerifyForm } from '../booking/OperatorBooking'
import { LoadState } from '../customer/CustomerRecords'
import { StaffQueue } from '../queue/QueuePages'

function Summary({ resource, administrator }) {
  const { t } = useLanguage()
  const summary = resource.data
  const metrics = administrator
    ? [['shopCustomers', 'customer_count'], ['todaysBookings', 'booking_count'],
      ['awaitingArrival', 'awaiting_arrival_count'], ['cancelledBookings', 'cancelled_count']]
    : [['todaysBookings', 'booking_count'], ['awaitingArrival', 'awaiting_arrival_count']]

  return (
    <div className={administrator ? 'operator-summary' : 'operator-summary staff-summary'}>
      <LoadState resource={resource} />
      {summary && <>
        <div className="shop-summary-title">
          <h2>{summary.shop.name}</h2>
          <p>{summary.shop.code}</p>
        </div>
        <dl className="shop-metrics">
          {metrics.map(([label, key]) => <StatCard key={key} label={t(label)} value={summary[key]} />)}
        </dl>
      </>}
    </div>
  )
}

function Dashboard({ shopId, administrator }) {
  const { t } = useLanguage()
  const summary = useResourceQuery(`/shops/${shopId}/dashboard`, readBooking)

  return (
    <>
      <Summary resource={summary} administrator={administrator} />
      <div className={administrator ? 'operator-workspace admin-workspace' : 'operator-workspace staff-workspace'}>
        <Panel className="operator-queue" aria-labelledby="dashboard-queue">
          <h2 id="dashboard-queue">{t('liveQueue')}</h2>
          <StaffQueue shopId={shopId} showShop={false} />
        </Panel>
        <Panel className="operator-check-in" aria-labelledby="dashboard-check-in">
          <h2 id="dashboard-check-in">{t('shopCheckIn')}</h2>
          <VerifyForm shopId={shopId} onVerified={summary.retry} />
        </Panel>
      </div>
      {administrator && <Link className="action-link" to="booking-slots">{t('manageSlots')}</Link>}
    </>
  )
}

export function ShopAdminDashboard() {
  return <OperatorShop title="shopAdminDashboard" className="operator-dashboard">
    {shopId => <Dashboard key={shopId} shopId={shopId} administrator />}
  </OperatorShop>
}

export function ShopStaffDashboard() {
  return <OperatorShop title="shopStaffDashboard" className="operator-dashboard">
    {shopId => <Dashboard key={shopId} shopId={shopId} administrator={false} />}
  </OperatorShop>
}
