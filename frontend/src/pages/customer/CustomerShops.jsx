import { ShopCard } from '../../components/domain/ServiceComponents'
import { Panel } from '../../components/ui'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { useLanguage } from '../../context/language'
import { useCustomerQuery } from '../../hooks/useCustomerQuery'
import { LoadState } from './CustomerRecords'

const PAGE_SIZE = 12

function ShopFilters({ districts, query, selected, onSearch }) {
  const { t } = useLanguage()

  function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    onSearch(fields.get('q').trim(), fields.get('district_id'))
  }

  return (
    <form className="shop-filters" onSubmit={submit}>
      <div>
        <label htmlFor="shop-search">{t('shopSearch')}</label>
        <input id="shop-search" type="search" name="q" defaultValue={query} maxLength={120} />
      </div>
      <div>
        <label htmlFor="district-filter">{t('district')}</label>
        <select name="district_id" id="district-filter" defaultValue={selected}>
          <option value="">{t('allDistricts')}</option>
          {districts.map(district => <option key={district.id} value={district.id}>{district.name}</option>)}
        </select>
      </div>
      <button type="submit" className="primary">{t('search')}</button>
    </form>
  )
}

function Location({ shop }) {
  return <p className="muted">{[shop.locality, shop.district_name].filter(Boolean).join(' · ')}</p>
}

export function ShopDiscoveryPage() {
  const { t } = useLanguage()
  const [params, setParams] = useSearchParams()
  const { search } = useLocation()
  const query = params.get('q') || ''
  const district = params.get('district_id') || ''
  const rawPage = Number(params.get('page'))
  const page = Number.isInteger(rawPage) && rawPage > 0 && rawPage <= 8334 ? rawPage : 1
  const filters = new URLSearchParams({ limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE, include_directory: 'true' })
  if (query) filters.set('q', query)
  if (district) filters.set('district_id', district)
  const resource = useCustomerQuery(`/shops?${filters}`)
  const districts = useCustomerQuery('/districts')

  function updateSearch(term, districtId, nextPage = 1) {
    const next = new URLSearchParams()
    if (term) next.set('q', term)
    if (districtId) next.set('district_id', districtId)
    if (nextPage > 1) next.set('page', nextPage)
    setParams(next)
  }

  return (
    <Panel>
      <h1>{t('findShops')}</h1>
      {districts.status === 'ready' ? (
        <ShopFilters key={`${query}:${district}`} districts={districts.data} query={query} selected={district} onSearch={updateSearch} />
      ) : <LoadState resource={districts} />}
      <LoadState resource={resource} />
      {resource.data && (
        <>
          {!resource.data.items.length && <p role="status">{t('noShopsFound')}</p>}
          <div className="shop-grid">
            {resource.data.items.map(shop => (
              <ShopCard key={shop.id} shop={shop} search={search} />
            ))}
          </div>
          {(page > 1 || resource.data.has_more) && (
            <nav className="pagination" aria-label={t('pages')}>
              <button type="button" className="secondary" disabled={page === 1} onClick={() => updateSearch(query, district, page - 1)}>{t('previous')}</button>
              <button type="button" className="secondary" disabled={!resource.data.has_more} onClick={() => updateSearch(query, district, page + 1)}>{t('next')}</button>
            </nav>
          )}
        </>
      )}
    </Panel>
  )
}

export function ShopDetailsPage() {
  const { t } = useLanguage()
  const { shopId } = useParams()
  const { search } = useLocation()
  const resource = useCustomerQuery(`/shops/${encodeURIComponent(shopId)}`)
  const shop = resource.data
  const destination = shop && Number.isFinite(shop.latitude) && Number.isFinite(shop.longitude)
    ? encodeURIComponent(`${shop.latitude},${shop.longitude}`) : null
  const hoursSource = t('hoursSourceUrl')

  return (
    <Panel>
      <h1>{shop?.name || t('shopDetails')}</h1>
      <LoadState resource={resource} />
      {shop && (
        <>
          <Location shop={shop} />
          <dl className="account-details">
            <div><dt>{t('shopCode')}</dt><dd>{shop.code}</dd></div>
            {shop.taluk && <div><dt>{t('shopTaluk')}</dt><dd>{shop.taluk}</dd></div>}
            <div><dt>{t(shop.directory_only && shop.address ? 'publishedShopArea' : 'address')}</dt><dd>{shop.address || t('notListed')}</dd></div>
            <div><dt>{t(shop.directory_only && shop.working_hours ? 'standardShopHours' : 'workingHours')}</dt>
              <dd>{shop.working_hours || t('notListed')}</dd></div>
          </dl>
          {shop.details_source && <p><a href={shop.details_source}>{t('assemblyShopSource')}</a></p>}
          {shop.directory_only && shop.working_hours && <p><a href={hoursSource}>{t('shopHoursSource')}</a></p>}
          {destination && <p><a className="action-link" href={`https://www.google.com/maps/dir/?api=1&destination=${destination}`}>
            {t('archivedShopDirections')}
          </a></p>}
          {shop.directory_only ? <p>{t('officialShopSource')}</p> :
            <Link className="accent action-link" to="book">{t('bookSlot')}</Link>}
        </>
      )}
      <Link className="action-link" to={`/portal/customer/shops${search}`}>{t('backToShops')}</Link>
    </Panel>
  )
}
