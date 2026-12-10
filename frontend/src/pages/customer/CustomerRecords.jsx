import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useCustomerQuery } from '../../hooks/useCustomerQuery'
import { saveCustomer } from '../../services/customer'

export function LoadState({ resource }) {
  const { t } = useLanguage()
  if (resource.status === 'loading') return <p role="status">{t('working')}</p>
  if (resource.status === 'missing') return <p role="status">{t('notFound')}</p>
  if (resource.status === 'failed') {
    return (
      <div>
        <p className="error" role="alert">{t('unavailable')}</p>
        <button type="button" className="secondary action-link" onClick={resource.retry}>{t('retry')}</button>
      </div>
    )
  }
  return null
}

function useSave(path, conflictMessage = 'duplicate') {
  const { authorized } = useAuth()
  const [state, setState] = useState({ pending: false, message: '', failed: false })

  async function save(payload) {
    setState({ pending: true, message: '', failed: false })
    try {
      const result = await authorized(token => saveCustomer(token, path, payload))
      setState({ pending: false, message: 'saved', failed: false })
      return result
    } catch (error) {
      const status = error.response?.status
      const message = status === 422 ? 'invalidDetails' : status === 409 ? conflictMessage : 'unavailable'
      setState({ pending: false, message, failed: true })
      return null
    }
  }

  return { ...state, save }
}

function SaveControl({ state, disabled = false }) {
  const { t } = useLanguage()
  return (
    <>
      {state.message && <p role={state.failed ? 'alert' : 'status'} className={state.failed ? 'error' : 'save-status'}>{t(state.message)}</p>}
      <button type="submit" className="primary" disabled={disabled || state.pending}>
        {t(state.pending ? 'working' : 'save')}
      </button>
    </>
  )
}

function ProfileForm({ profile, districts }) {
  const { t } = useLanguage()
  const state = useSave('/profile')

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    await state.save({
      full_name: fields.get('full_name').trim(),
      locality: fields.get('locality').trim(),
      district_id: fields.get('district_id'),
    })
  }

  return (
    <form className="auth-form customer-form" aria-busy={state.pending} onSubmit={submit}>
      <label htmlFor="full-name">{t('fullName')}</label>
      <input id="full-name" name="full_name" autoComplete="name" minLength={2} maxLength={120} defaultValue={profile?.full_name} required />
      <label htmlFor="locality">{t('locality')}</label>
      <input id="locality" name="locality" autoComplete="address-level2" minLength={2} maxLength={100} defaultValue={profile?.locality} required />
      <label htmlFor="district">{t('district')}</label>
      <select id="district" name="district_id" defaultValue={profile?.district_id || ''} required>
        <option value="">{t('chooseDistrict')}</option>
        {districts.map(district => <option key={district.id} value={district.id}>{district.name}</option>)}
      </select>
      {!districts.length && <p className="muted">{t('noDistricts')}</p>}
      <SaveControl state={state} disabled={!districts.length} />
    </form>
  )
}

export function ProfilePage() {
  const { t } = useLanguage()
  const profile = useCustomerQuery('/profile')
  const districts = useCustomerQuery('/districts')
  const ready = profile.status === 'ready' && districts.status === 'ready'

  return (
    <section className="content-card">
      <h1>{t('customerProfile')}</h1>
      {ready ? <ProfileForm profile={profile.data} districts={districts.data} /> : (
        <LoadState resource={profile.status !== 'ready' ? profile : districts} />
      )}
    </section>
  )
}

function CardForm({ initialCard }) {
  const { t } = useLanguage()
  const [card, setCard] = useState(initialCard)
  const state = useSave('/ration-card', 'cardConflict')

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const payload = { household_size: Number(fields.get('household_size')) }
    if (!card) payload.number = fields.get('number').trim()
    const result = await state.save(payload)
    if (result) setCard(result)
  }

  return (
    <>
      {card ? <p><strong>{t('cardNumber')}</strong> <span dir="ltr">{card.masked_number}</span></p> : <p className="muted">{t('cardHelp')}</p>}
      <form className="auth-form customer-form" aria-busy={state.pending} onSubmit={submit}>
        {!card && <>
          <label htmlFor="card-number">{t('cardNumber')}</label>
          <input id="card-number" name="number" autoComplete="off" minLength={6} maxLength={32} required />
        </>}
        <label htmlFor="household-size">{t('household')}</label>
        <input id="household-size" name="household_size" type="number" min={1} max={30} step={1} defaultValue={card?.household_size} required />
        <SaveControl state={state} />
      </form>
    </>
  )
}

export function RationCardPage() {
  const { t } = useLanguage()
  const card = useCustomerQuery('/ration-card')

  return (
    <section className="content-card">
      <h1>{t('rationCard')}</h1>
      {card.status === 'ready' ? <CardForm initialCard={card.data} /> : <LoadState resource={card} />}
    </section>
  )
}

const units = { kg: 'unitKg', g: 'unitG', l: 'unitL', count: 'unitCount' }

export function EntitlementsPage() {
  const { language, t } = useLanguage()
  const resource = useCustomerQuery('/entitlements')
  const data = resource.data
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  const month = new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric', timeZone: 'UTC' })
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 3 })

  return (
    <section className="content-card">
      <h1>{t('entitlements')}</h1>
      <LoadState resource={resource} />
      {data && (
        <>
          <p className="muted">{month.format(new Date(data.month))}</p>
          {!data.has_ration_card && <Link className="action-link" to="../ration-card">{t('rationCard')}</Link>}
          {data.has_ration_card && !data.items.length && <p>{t('noEntitlements')}</p>}
          {data.items.length > 0 && (
            <div className="entitlements-grid">
              {data.items.map(item => (
                <article className="shop-card" key={item.commodity_id}>
                  <h2>{language === 'ta' && item.name_ta ? item.name_ta : item.name}</h2>
                  <dl className="quantity-list">
                    {['allocated', 'distributed', 'remaining'].map(label => (
                      <div key={label}>
                        <dt>{t(label)}</dt>
                        <dd>{number.format(item[`${label}_quantity`])} {units[item.unit] ? t(units[item.unit]) : item.unit}</dd>
                      </div>
                    ))}
                  </dl>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  )
}
