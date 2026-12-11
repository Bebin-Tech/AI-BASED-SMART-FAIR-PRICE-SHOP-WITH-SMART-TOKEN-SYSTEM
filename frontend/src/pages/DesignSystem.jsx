import { Accordion, Avatar, Badge, Breadcrumbs, Checkbox, Combobox, DatePicker, Divider, Input, Radio, Select, Switch, Tabs, Textarea } from '../components/ui/Foundations'
import { useState } from 'react'
import { useLanguage } from '../context/language'
import { ThemeToggle } from '../context/theme'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { AlertBanner, Button, ConfirmDialog, EmptyState, ErrorState, OTPInput, PageHeader, Panel, Skeleton, StatusBadge } from '../components/ui'
import { BookingStepper, DataTable, EntitlementMeter, QueueTracker, SlotPicker, StatCard, TokenTicket } from '../components/domain/ServiceComponents'

const statuses = ['BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'NO_SHOW']
const slot = { id: 'preview', starts_at: '2026-12-11T08:00:00Z', ends_at: '2026-12-11T09:00:00Z', available: 2 }
const token = { ...slot, status: 'WAITING', token_number: 'FPS-012', shop_name: 'FPS' }
const commodity = { name: 'Rice', name_ta: 'அரிசி', allocated_quantity: 20, distributed_quantity: 5, remaining_quantity: 15 }

export default function DesignSystem() {
  const { t } = useLanguage()
  const [selected, setSelected] = useState('')
  const [open, setOpen] = useState(false)
  return <main className="portal-content civic-preview">
    <Panel>
      <PageHeader title={t('designSystem')}><div className="row-actions"><ThemeToggle /><LanguageSwitch /></div></PageHeader>
      <p>{t('designPreviewNote')}</p>
      <div className="row-actions">{['primary', 'accent', 'secondary', 'ghost', 'danger'].map((variant, index) =>
        <Button key={variant} variant={variant} size={['sm', 'md', 'lg', 'xl', 'md'][index]}>{t('save')}</Button>)}
        <Button loading>{t('working')}</Button><Button disabled>{t('save')}</Button>
      </div>
      <div className="row-actions">{statuses.map(status => <StatusBadge key={status} status={status} />)}</div>
      <Divider />
      <Breadcrumbs label={t('navigation')} items={[{ label: t('designSystem') }]} />
      <div className="government-filters">
        <Input label={t('complaintSubject')} />
        <Select label={t('governmentTokenStatus')}><option>{t('BOOKED')}</option><option>{t('COMPLETED')}</option></Select>
        <Combobox label={t('governmentCommodity')} options={[{ value: commodity.name, label: commodity.name }]} />
        <DatePicker label={t('collectionDate')} />
        <Textarea label={t('complaintDescription')} rows={2} />
        <Checkbox label={t('markRead')} /><Radio name="preview" label={t('WAITING')} />
        <Switch label={t('notifications')} />
        <div><Avatar label={t('account')} initials="FPS" /> <Badge>{t('lowStock')}</Badge></div>
      </div>
      <Tabs label={t('designSystem')} items={[{ label: t('designSystem'), content: t('designPreviewNote') },
        { label: t('governmentTokenStatus'), content: <StatusBadge status="COMPLETED" /> }]} />
      <Accordion items={[{ title: t('shopDetails'), content: <p>{t('designPreviewNote')}</p> }]} />
      <BookingStepper step={2} /><SlotPicker items={[slot, { ...slot, id: 'full', available: 0 }]} selected={selected} onSelect={setSelected} />
      <form className="auth-form"><label htmlFor="preview-otp">{t('code')}</label><OTPInput id="preview-otp" name="code" /></form>
      <ConfirmDialog open={open} onOpenChange={setOpen} title={t('cancelBooking')} description={t('confirmCancel')}
        trigger={<Button variant="secondary">{t('cancelBooking')}</Button>} confirmLabel={t('confirmCancelAction')} onConfirm={() => setOpen(false)} />
    </Panel>
    <div className="portal-grid">
      <TokenTicket booking={token} />
      <QueueTracker data={{ own_token: token, position: 3, waiting_count: 6 }} />
      <EntitlementMeter item={commodity} format={number => number} />
    </div>
    <Panel>
      <dl><StatCard label={t('todaysBookings')} value={2} /></dl>
      <DataTable label={t('bookings')}>
        <thead><tr><th scope="col">{t('yourToken')}</th><th scope="col">{t('governmentTokenStatus')}</th></tr></thead>
        <tbody><tr><td>{token.token_number}</td><td><StatusBadge status={token.status} /></td></tr></tbody>
      </DataTable>
      <AlertBanner>{t('queueLive')}</AlertBanner><EmptyState>{t('noBookings')}</EmptyState>
      <Skeleton label={t('working')} /><ErrorState onRetry={() => setOpen(true)}>{t('unavailable')}</ErrorState>
    </Panel>
  </main>
}
