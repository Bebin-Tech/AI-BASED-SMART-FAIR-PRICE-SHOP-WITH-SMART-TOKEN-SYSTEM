import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Clock3, LoaderCircle, RotateCcw } from 'lucide-react'
import * as Dialog from '@radix-ui/react-dialog'
import { useLanguage } from '../../context/language'

const controlClass = (variant, className) => `${variant} ${className || ''}`.trim()

export function Spinner() {
  return <LoaderCircle size={18} className="civic-spinner" aria-hidden="true" />
}

export function Button({ variant = 'primary', size = 'md', className, loading, disabled, children, ...props }) {
  return <button className={controlClass(variant, className)} data-size={size}
    disabled={disabled || loading} aria-busy={loading || undefined} {...props}>
    {loading && <Spinner />}{children}
  </button>
}

export function IconButton({ label, children, ...props }) {
  return <Button type="button" variant="ghost" className="icon-button" aria-label={label} title={label} {...props}>{children}</Button>
}

export function ButtonLink({ variant = 'secondary', size = 'md', className, ...props }) {
  return <Link className={controlClass(variant, className)} data-size={size} {...props} />
}

export function Panel({ as: Element = 'section', className, ...props }) {
  return <Element className={controlClass('content-card', className)} {...props} />
}

export function PageHeader({ title, children, breadcrumbs }) {
  return <header className="page-heading">
    <div>{breadcrumbs}<h1>{title}</h1></div>{children}
  </header>
}

export function StatusBadge({ children, tone = 'neutral', status }) {
  const { t } = useLanguage()
  return <span className="status-badge" data-tone={tone} data-token={status}>
    {status === 'NOW_SERVING' && <span className="status-dot" aria-hidden="true" />}
    {status === 'EXPIRED' && <Clock3 size={14} aria-hidden="true" />}
    {status ? t(status) : children}
  </span>
}

export function EmptyState({ children, icon: Icon, action }) {
  return <div className="empty-state">{Icon && <Icon size={20} aria-hidden="true" />}
    <p role="status">{children}</p>{action}
  </div>
}

export function Skeleton({ label }) {
  return <div role="status" className="civic-skeleton">
    <span className="sr-only">{label}</span><span aria-hidden="true" /><span aria-hidden="true" />
  </div>
}

export function AlertBanner({ children, tone = 'info' }) {
  return <p className="civic-alert" data-tone={tone} role={tone === 'danger' ? 'alert' : 'status'}>{children}</p>
}

export function ErrorState({ children, onRetry }) {
  const { t } = useLanguage()
  return <div><AlertBanner tone="danger">{children}</AlertBanner>
    {onRetry && <Button type="button" variant="secondary" className="action-link" onClick={onRetry}>
      <RotateCcw size={16} aria-hidden="true" />{t('retry')}
    </Button>}
  </div>
}

export function OTPInput({ id, name, invalid }) {
  const [value, setValue] = useState('')
  return <div className="civic-otp">
    <input id={id} name={name} value={value} onChange={event => setValue(event.target.value.replace(/\D/g, '').slice(0, 6))}
      inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" aria-invalid={invalid || undefined} required />
    <span className="civic-otp-cells" aria-hidden="true">
      {Array.from({ length: 6 }, (_, index) => <span key={index} data-active={index === value.length}>{value[index]}</span>)}
    </span>
  </div>
}

export function Modal({ open, onOpenChange, trigger, title, description, children, className = '' }) {
  return <Dialog.Root open={open} onOpenChange={onOpenChange}>
    {trigger && <Dialog.Trigger asChild>{trigger}</Dialog.Trigger>}
    <Dialog.Portal>
      <Dialog.Overlay className="civic-overlay" />
      <Dialog.Content className={controlClass('civic-modal', className)} {...(!description && { 'aria-describedby': undefined })}>
        <Dialog.Title asChild><h2>{title}</h2></Dialog.Title>
        {description && <Dialog.Description>{description}</Dialog.Description>}
        {children}
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
}

export function ConfirmDialog({
  title, description, trigger, confirmLabel, cancelLabel, pending, onConfirm, open, onOpenChange, children, className,
}) {
  const { t } = useLanguage()
  return <Modal {...{ title, description, trigger, open, onOpenChange, className }}>
    {children}
    <div className="row-actions">
      <Dialog.Close asChild><Button type="button" variant="secondary" disabled={pending}>{cancelLabel ?? t('closeDialog')}</Button></Dialog.Close>
      <Button type="button" variant="danger" loading={pending} onClick={onConfirm}>{confirmLabel}</Button>
    </div>
  </Modal>
}

export function Pagination({ page, hasMore, onChange }) {
  const { t } = useLanguage()
  if (!page && !hasMore) return null
  return <nav className="pagination" aria-label={t('pages')}>
    <Button type="button" variant="secondary" disabled={!page} onClick={() => onChange(page - 1)}>{t('previous')}</Button>
    <Button type="button" variant="secondary" disabled={!hasMore} onClick={() => onChange(page + 1)}>{t('next')}</Button>
  </nav>
}
