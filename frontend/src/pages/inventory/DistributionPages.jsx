import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { OperatorShop } from '../../layouts/OperatorShop'
import { rolePaths } from '../../routes/roles'
import { readBooking } from '../../services/bookings'
import { LoadState } from '../customer/CustomerRecords'
import { InventoryFeedback, InventoryPager, commodityName, operationDate, quantityText, useInventoryAction } from './InventoryShared'

export function RecordDistributionPage() {
  const { shopId, entryId } = useParams()
  const { session } = useAuth()
  const { language, t } = useLanguage()
  const navigate = useNavigate()
  const endpoint = `/shops/${encodeURIComponent(shopId)}/queue/${encodeURIComponent(entryId)}/distribution`
  const draft = useResourceQuery(endpoint, readBooking)
  const action = useInventoryAction()
  const root = rolePaths[session.account.role]

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const items = draft.data.items.map(item => ({
      commodity_id: item.commodity_id, quantity: form.get(item.commodity_id),
    })).filter(item => Number(item.quantity) > 0)
    if (!items.length) {
      const input = event.currentTarget.querySelector('input:not(:disabled)')
      if (input) {
        input.setCustomValidity(t('selectPositiveQuantity'))
        input.reportValidity()
      }
      return
    }
    const result = await action.submit(endpoint, { items })
    if (result) navigate(`${root}/distributions/${result.id}`, { replace: true })
  }

  return (
    <section className="content-card">
      <h1>{t('recordDistribution')}</h1>
      <Link className="action-link" to={`${root}/queue`}>{t('liveQueue')}</Link>
      <LoadState resource={draft} />
      {draft.data && <>
        <p><strong>{draft.data.token_number}</strong></p>
        {!draft.data.items.some(item => Number(item.eligible_quantity) > 0) && <p>{t('noEligibleStock')}</p>}
        <form className="auth-form customer-form" onSubmit={submit}>
          {draft.data.items.map(item => (
            <div className="distribution-choice" key={item.commodity_id}>
              <label htmlFor={item.commodity_id}>{commodityName(item, language)}</label>
              <p className="field-hint">
                {t('remaining')} {quantityText(item.remaining_quantity, item.unit, language, t)}
                {' · '}{t('onHand')} {quantityText(item.on_hand, item.unit, language, t)}
              </p>
              <input id={item.commodity_id} name={item.commodity_id} type="number" step="0.001" min="0"
                max={item.eligible_quantity} placeholder="0" disabled={Number(item.eligible_quantity) === 0}
                aria-label={`${t('distributed')} ${commodityName(item, language)}`}
                onInput={event => event.currentTarget.form.querySelectorAll('input')
                  .forEach(input => input.setCustomValidity(''))} />
            </div>
          ))}
          <InventoryFeedback action={action} />
          <button className="primary" disabled={action.pending || !draft.data.items.some(item => Number(item.eligible_quantity) > 0)}>
            {t(action.pending ? 'working' : 'recordDistribution')}
          </button>
        </form>
      </>}
    </section>
  )
}

function DistributionList({ endpoint }) {
  const { language, t } = useLanguage()
  const [page, setPage] = useState(0)
  const resource = useResourceQuery(`${endpoint}?limit=20&offset=${page * 20}`, readBooking)
  return <>
    <LoadState resource={resource} />
    {resource.data && !resource.data.items.length && <p>{t('noDistributions')}</p>}
    {resource.data && (
      <>
        <ul className="shops-list">{resource.data.items.map(receipt => (
          <li key={receipt.id} className="shop-row">
            <span><strong>{receipt.receipt_number}</strong><br />{receipt.shop_name} · {operationDate(receipt.created_at, language)}</span>
            <Link className="action-link" to={receipt.id}>{t('viewReceipt')}</Link>
          </li>
        ))}</ul>
        <InventoryPager page={page} setPage={setPage} more={resource.data.has_more} />
      </>
    )}
  </>
}

export function ShopDistributionsPage() {
  return <OperatorShop title="distributions">
    {shop => <DistributionList key={shop} endpoint={`/shops/${shop}/distributions`} />}
  </OperatorShop>
}

export function CustomerDistributionsPage() {
  const { t } = useLanguage()
  return <section className="content-card">
    <h1>{t('distributions')}</h1>
    <DistributionList endpoint="/customer/distributions" />
  </section>
}

export function ReceiptPage() {
  const { receiptId } = useParams()
  const { session } = useAuth()
  const { language, t } = useLanguage()
  const resource = useResourceQuery(`/distributions/${encodeURIComponent(receiptId)}/receipt`, readBooking)
  const receipt = resource.data
  return (
    <article className="content-card receipt-print">
      <h1>{t('receipt')}</h1>
      <LoadState resource={resource} />
      {receipt && <>
        <dl className="account-details">
          <div><dt>{t('receiptNumber')}</dt><dd>{receipt.receipt_number}</dd></div>
          <div><dt>{t('assignedShop')}</dt><dd>{receipt.shop_name}</dd></div>
          <div><dt>{t('tokenNumber')}</dt><dd>{receipt.token_number}</dd></div>
          <div><dt>{t('recordedAt')}</dt><dd>{operationDate(receipt.created_at, language)}</dd></div>
        </dl>
        <h2 className="section-top">{t('distributed')}</h2>
        <dl className="quantity-list">{receipt.items.map(item => (
          <div key={item.commodity_id}>
            <dt>{language === 'ta' && item.commodity_name_ta ? item.commodity_name_ta : item.commodity_name}</dt>
            <dd>{quantityText(item.quantity, item.unit, language, t)}</dd>
          </div>
        ))}</dl>
        <button type="button" className="primary action-link receipt-actions" onClick={() => window.print()}>{t('printReceipt')}</button>
      </>}
      <Link className="action-link receipt-actions" to={`${rolePaths[session.account.role]}/distributions`}>{t('distributions')}</Link>
    </article>
  )
}
