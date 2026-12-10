import { Button } from '../../components/ui'
import { useState } from 'react'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { readBooking, writeBooking } from '../../services/bookings'

const errors = {
  'Stock cannot become negative': 'negativeStock',
  'Stock exceeds the maximum supported quantity': 'stockTooLarge',
  'Stock request already recorded with different values': 'stockRequestConflict',
  'Set up stock for this commodity first': 'stockSetupRequired',
  'Allocation cannot be below the quantity already distributed': 'allocationTooLow',
  'Quantity exceeds the available stock': 'insufficientStock',
  'Quantity exceeds the remaining entitlement': 'insufficientEntitlement',
  'Distribution already recorded with different quantities': 'distributionConflict',
  'This customer is not being served': 'distributionNotServing',
  'Commodity code already exists': 'commodityCodeConflict',
}

export function useInventoryAction() {
  const { authorized } = useAuth()
  const [result, setResult] = useState({ pending: false, error: '', saved: false })
  async function submit(path, data, method = 'post') {
    setResult({ pending: true, error: '', saved: false })
    try {
      const value = await authorized(token => writeBooking(token, path, data, method))
      setResult({ pending: false, error: '', saved: true })
      return value
    } catch (failure) {
      const status = failure.response?.status
      const detail = failure.response?.data?.detail
      const error = typeof detail === 'string' && Object.hasOwn(errors, detail)
        ? errors[detail] : status === 422 ? 'invalidDetails' : status === 409 ? 'inventoryConflict' : 'unavailable'
      setResult({ pending: false, error, saved: false })
      return null
    }
  }
  return { ...result, submit }
}

async function readChoices(token, endpoint, signal) {
  const items = []
  let more = true
  while (more) {
    const data = await readBooking(token, `${endpoint}?limit=100&offset=${items.length}`, signal)
    items.push(...data.items)
    more = data.has_more
  }
  return items
}

export function useCommodityChoices() {
  return useResourceQuery('/catalog/commodities', readChoices)
}

export function InventoryFeedback({ action }) {
  const { t } = useLanguage()
  if (action.error) return <p className="error" role="alert">{t(action.error)}</p>
  if (action.saved) return <p className="save-status" role="status">{t('saved')}</p>
  return null
}

export function CommoditySelect({ items, id }) {
  const { language, t } = useLanguage()
  return (
    <>
      <label htmlFor={id}>{t('commodity')}</label>
      <select id={id} name="commodity_id" defaultValue="" required>
        <option value="">{t('chooseCommodity')}</option>
        {items.map(item => <option value={item.id} key={item.id}>{commodityName(item, language)}</option>)}
      </select>
    </>
  )
}

export function commodityName(item, language) {
  return language === 'ta' && item.name_ta ? item.name_ta : item.name
}

const unitKeys = { kg: 'unitKg', g: 'unitG', l: 'unitL', count: 'unitCount' }

export function quantityText(value, unit, language, t) {
  const number = new Intl.NumberFormat(language === 'ta' ? 'ta-IN' : 'en-IN', { maximumFractionDigits: 3 })
  return `${number.format(value)} ${Object.hasOwn(unitKeys, unit) ? t(unitKeys[unit]) : unit}`
}

export function InventoryPager({ page, setPage, more }) {
  const { t } = useLanguage()
  return !page && !more ? null : (
    <nav className="pagination" aria-label={t('pages')}>
      <Button variant="secondary" type="button" disabled={!page} onClick={() => setPage(page - 1)}>{t('previous')}</Button>
      <Button variant="secondary" type="button" disabled={!more || page >= 5000} onClick={() => setPage(page + 1)}>{t('next')}</Button>
    </nav>
  )
}

export function operationDate(value, language, type = 'medium') {
  return new Intl.DateTimeFormat(language === 'ta' ? 'ta-IN' : 'en-IN', {
    dateStyle: type, timeStyle: 'short', timeZone: 'Asia/Kolkata',
  }).format(new Date(value))
}
