import { useLanguage } from '../context/language'
import { useOperatorShop } from '../context/operatorShop'

export function OperatorShop({ children, title, className = 'content-card' }) {
  const { t } = useLanguage()
  const { shops, shop, select, directory } = useOperatorShop()

  return (
    <section className={className}>
      <header className="operator-heading">
        <h1>{t(title)}</h1>
        {shops.length > 1 && shop && (
          <div className="operator-picker">
            <label htmlFor="operator-shop">{t('assignedShop')}</label>
            <select id="operator-shop" value={shop.id} onChange={event => select(event.target.value)}>
              {shops.map(entry => (
                <option key={entry.id} value={entry.id}>{entry.code ? `${entry.name} · ${entry.code}` : entry.name}</option>
              ))}
            </select>
          </div>
        )}
      </header>
      {!shops.length && <p role={directory.status === 'failed' ? 'alert' : 'status'}>
        {t(directory.status === 'loading' ? 'working' : directory.status === 'failed' ? 'unavailable' : 'noShops')}
      </p>}
      {!shops.length && directory.status === 'failed' && (
        <button type="button" className="secondary action-link" onClick={directory.retry}>{t('retry')}</button>
      )}
      {shop && children(shop.id)}
    </section>
  )
}
