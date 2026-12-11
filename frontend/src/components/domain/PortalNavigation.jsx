import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bell, CalendarDays, ClipboardList, House, Search, Store, UserRound } from 'lucide-react'
import { AlertBanner, ButtonLink, IconButton, Modal } from '../ui'
import { useLanguage } from '../../context/language'

const shortcuts = [
  ['', 'homeShortcut', House], ['/bookings', 'tokenShortcut', CalendarDays],
  ['/shops', 'shopShortcut', Store], ['/distributions', 'historyShortcut', ClipboardList],
  ['/profile', 'profileShortcut', UserRound],
]

export function MobileBottomNav({ root, pathname }) {
  const { t } = useLanguage()
  return <nav className="customer-bottom-nav" aria-label={t('customerNav')}>
    {shortcuts.map(([suffix, label, Icon]) => {
      const path = root + suffix
      const active = pathname === path || Boolean(suffix && pathname.startsWith(path + '/'))
      return <Link key={suffix} to={path} aria-current={active ? 'page' : undefined}>
        <Icon size={20} strokeWidth={1.75} aria-hidden="true" /><span>{t(label)}</span>
      </Link>
    })}
  </nav>
}

export function CommandPalette({ root, items }) {
  const { t } = useLanguage()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  function change(next) {
    setOpen(next)
    if (!next) setQuery('')
  }
  useEffect(() => {
    function openSearch(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setOpen(true)
      }
    }
    window.addEventListener('keydown', openSearch)
    return () => window.removeEventListener('keydown', openSearch)
  }, [])
  const matches = items.filter(([, label]) => t(label).toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()))
  return <Modal open={open} onOpenChange={change} title={t('adminSearch')} description={t('adminSearchHint')}
    trigger={<IconButton label={t('adminSearch')}><Search size={20} strokeWidth={1.75} /></IconButton>}>
    <form onSubmit={event => {
      event.preventDefault()
      if (matches.length) { change(false); navigate(root + matches[0][0]) }
    }}>
      <input aria-label={t('adminSearchHint')} type="search" value={query} onChange={event => setQuery(event.target.value)} />
      <div className="civic-command-results">
        {matches.map(([suffix, label]) => <ButtonLink key={suffix} to={root + suffix} variant="ghost" onClick={() => change(false)}>{t(label)}</ButtonLink>)}
        {!matches.length && <p role="status">{t('adminSearchEmpty')}</p>}
      </div>
    </form>
  </Modal>
}

export function OfflineBanner() {
  const { t } = useLanguage()
  const [online, setOnline] = useState(() => navigator.onLine)
  useEffect(() => {
    function update() { setOnline(navigator.onLine) }
    window.addEventListener('online', update)
    window.addEventListener('offline', update)
    return () => {
      window.removeEventListener('online', update)
      window.removeEventListener('offline', update)
    }
  }, [])
  return online ? null : <AlertBanner tone="warning">{t('offlineNotice')}</AlertBanner>
}

export function ProfileMenu({ root, customer }) {
  const { t } = useLanguage()
  return <DropdownMenu.Root>
    <DropdownMenu.Trigger asChild>
      <IconButton label={t('profileMenu')}><UserRound size={20} strokeWidth={1.75} /></IconButton>
    </DropdownMenu.Trigger>
    <DropdownMenu.Portal>
      <DropdownMenu.Content className="civic-profile-menu" align="end" sideOffset={6}>
        <DropdownMenu.Item asChild><Link to={`${root}/account`}>{t('account')}</Link></DropdownMenu.Item>
        {customer && <DropdownMenu.Item asChild><Link to={`${root}/profile`}>{t('customerProfile')}</Link></DropdownMenu.Item>}
      </DropdownMenu.Content>
    </DropdownMenu.Portal>
  </DropdownMenu.Root>
}

export { Bell }
