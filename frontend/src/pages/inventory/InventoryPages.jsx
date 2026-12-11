import { DataTable, StockLevelBar } from '../../components/domain/ServiceComponents'
import { Button, ConfirmDialog, Panel } from '../../components/ui'
import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { OperatorShop } from '../../layouts/OperatorShop'
import { rolePaths } from '../../routes/roles'
import { readBooking } from '../../services/bookings'
import { collectionDate } from '../../utils/bookingTimes'
import { LoadState } from '../customer/CustomerRecords'
import {
  CommoditySelect, InventoryFeedback, InventoryPager, commodityName, operationDate, quantityText,
  useCommodityChoices, useInventoryAction,
} from './InventoryShared'

function CommodityForm({ selected, onSaved }) {
  const { t } = useLanguage()
  const action = useInventoryAction()

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const body = { name: form.get('name'), name_ta: form.get('name_ta').trim() || null }
    if (!selected) Object.assign(body, { code: form.get('code'), unit: form.get('unit') })
    const result = await action.submit(selected ? `/catalog/commodities/${selected.id}` : '/catalog/commodities',
      body, selected ? 'put' : 'post')
    if (result) onSaved()
  }

  return (
    <form className="auth-form customer-form" onSubmit={submit}>
      {!selected && <>
        <label htmlFor="commodity-code">{t('commodityCode')}</label>
        <input id="commodity-code" name="code" minLength={2} maxLength={32} required />
        <label htmlFor="commodity-unit">{t('commodityUnit')}</label>
        <input id="commodity-unit" name="unit" maxLength={12} placeholder="kg" required />
      </>}
      <label htmlFor="commodity-name">{t('commodityName')}</label>
      <input id="commodity-name" name="name" defaultValue={selected?.name} maxLength={100} required />
      <label htmlFor="commodity-name-tamil">{t('commodityNameTamil')}</label>
      <input id="commodity-name-tamil" name="name_ta" defaultValue={selected?.name_ta} maxLength={100} />
      <InventoryFeedback action={action} />
      <button type="submit" className="primary" disabled={action.pending}>{t(selected ? 'save' : 'addCommodity')}</button>
    </form>
  )
}

export function CommodityCatalogPage() {
  const { language, t } = useLanguage()
  const [page, setPage] = useState(0)
  const [editing, setEditing] = useState(null)
  const [formRevision, setFormRevision] = useState(0)
  const catalog = useResourceQuery(`/catalog/commodities?limit=20&offset=${page * 20}`, readBooking)
  return (
    <Panel>
      <h1>{t('commodityCatalog')}</h1>
      <CommodityForm key={`${editing?.id || 'new'}-${formRevision}`} selected={editing} onSaved={() => {
        setEditing(null)
        setFormRevision(previous => previous + 1)
        catalog.retry()
      }} />
      {editing && <button type="button" className="secondary action-link" onClick={() => setEditing(null)}>{t('addCommodity')}</button>}
      <LoadState resource={catalog} />
      {catalog.data && <>
        <ul className="shops-list">{catalog.data.items.map(item => <li className="shop-row" key={item.id}>
          <span><strong>{commodityName(item, language)}</strong> · {item.code} · {item.unit}</span>
          <button type="button" className="secondary" aria-label={`${t('editCommodity')} ${item.name}`}
            onClick={() => setEditing(item)}>{t('editCommodity')}</button>
        </li>)}</ul>
        <InventoryPager page={page} setPage={setPage} more={catalog.data.has_more} />
      </>}
    </Panel>
  )
}

function SetupForm({ shopId, choices, refresh }) {
  const { t } = useLanguage()
  const action = useInventoryAction()
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (await action.submit(`/shops/${shopId}/inventory/${form.get('commodity_id')}`,
      { low_stock_level: form.get('threshold') }, 'put')) refresh()
  }
  return (
    <form className="auth-form customer-form" onSubmit={submit}>
      <h2>{t('stockSetup')}</h2>
      <CommoditySelect items={choices} id="stock-setup-commodity" />
      <label htmlFor="stock-threshold">{t('stockThreshold')}</label>
      <input id="stock-threshold" name="threshold" type="number" min="0" step="0.001" required />
      <InventoryFeedback action={action} />
      <Button disabled={action.pending || !choices.length}>{t('save')}</Button>
    </form>
  )
}

function MovementForm({ shopId, choices, refresh }) {
  const { t } = useLanguage()
  const action = useInventoryAction()
  const request = useRef(null)
  const [kind, setKind] = useState('INCOMING')
  const [review, setReview] = useState(null)

  async function submit(event) {
    event.preventDefault()
    const node = event.currentTarget
    const form = new FormData(node)
    const body = { commodity_id: form.get('commodity_id'), kind, quantity_delta: form.get('delta'), reason: form.get('reason') }
    if (kind === 'ADJUSTMENT') setReview({ node, body })
    else await record(node, body)
  }

  async function record(node, body) {
    const signature = JSON.stringify(body)
    if (request.current?.signature !== signature) request.current = { signature, id: crypto.randomUUID() }
    if (await action.submit(`/shops/${shopId}/stock-transactions`, { ...body, request_id: request.current.id })) {
      request.current = null
      node.reset()
      setKind('INCOMING')
      refresh()
    }
    setReview(null)
  }

  return (
    <form className="auth-form customer-form" onSubmit={submit}>
      <h2>{t('stockMovement')}</h2>
      <CommoditySelect items={choices} id="stock-movement-commodity" />
      <label htmlFor="stock-kind">{t('stockMovementType')}</label>
      <select id="stock-kind" value={kind} onChange={event => setKind(event.target.value)}>
        <option value="INCOMING">{t('INCOMING')}</option>
        <option value="ADJUSTMENT">{t('ADJUSTMENT')}</option>
      </select>
      <label htmlFor="stock-delta">{t(kind === 'INCOMING' ? 'receivedQuantity' : 'signedAdjustment')}</label>
      <input id="stock-delta" name="delta" type="number" min={kind === 'INCOMING' ? '0.001' : undefined} step="0.001" required />
      <label htmlFor="stock-reason">{t('stockReason')}</label>
      <input id="stock-reason" name="reason" maxLength={240} required />
      <InventoryFeedback action={action} />
      <Button loading={action.pending} disabled={!choices.length}>{t('recordStock')}</Button>
      <ConfirmDialog open={Boolean(review)} onOpenChange={open => { if (!open && !action.pending) setReview(null) }}
        title={t('confirmStock')} description={review && `${t('confirmStockDetail')} ${review.body.quantity_delta} · ${review.body.reason}`}
        confirmLabel={t('confirmStock')} pending={action.pending} onConfirm={() => record(review.node, review.body)} />
    </form>
  )
}

function ShopInventory({ shopId }) {
  const { session } = useAuth()
  const { language, t } = useLanguage()
  const [page, setPage] = useState(0)
  const [historyPage, setHistoryPage] = useState(0)
  const [filter, setFilter] = useState('')
  const catalog = useCommodityChoices()
  const endpoint = `/shops/${shopId}`
  const stocks = useResourceQuery(`${endpoint}/inventory?limit=20&offset=${page * 20}`, readBooking)
  const options = new URLSearchParams({ limit: 20, offset: historyPage * 20 })
  if (filter) options.set('commodity_id', filter)
  const history = useResourceQuery(`${endpoint}/stock-transactions?${options}`, readBooking)

  function refresh() {
    stocks.retry()
    history.retry()
  }

  return (
    <>
      <LoadState resource={catalog} />
      {catalog.data && session.account.role === 'SHOP_ADMIN' && <div className="inventory-forms">
        <SetupForm shopId={shopId} choices={catalog.data} refresh={refresh} />
        <MovementForm shopId={shopId} choices={catalog.data} refresh={refresh} />
      </div>}
      <LoadState resource={stocks} />
      {!!stocks.data && !stocks.data.items.length && <p>{t('emptyInventory')}</p>}
      {!!stocks.data?.items.length && (
        <DataTable label={t('inventory')} dense><thead><tr><th scope="col">{t('commodity')}</th><th scope="col">{t('onHand')}</th>
            <th scope="col">{t('stockThreshold')}</th><th scope="col">{t('stockStatus')}</th></tr></thead>
            <tbody>{stocks.data.items.map(({ commodity, on_hand, low_stock_level, low_stock }) => (
              <tr key={commodity.id}>
                <th scope="row">{commodityName(commodity, language)}</th>
                <td>{quantityText(on_hand, commodity.unit, language, t)}</td>
                <td>{quantityText(low_stock_level, commodity.unit, language, t)}</td>
                <td><StockLevelBar onHand={on_hand} threshold={low_stock_level} low={low_stock} /></td>
              </tr>
            ))}</tbody>
          </DataTable>
      )}
      {stocks.data && <InventoryPager page={page} setPage={setPage} more={stocks.data.has_more} />}
      <h2 className="section-top">{t('stockHistory')}</h2>
      {!!catalog.data?.length && (
        <div className="operator-filters">
          <div>
            <label htmlFor="history-commodity">{t('commodity')}</label>
            <select id="history-commodity" value={filter} onChange={event => {
              setFilter(event.target.value)
              setHistoryPage(0)
            }}>
              <option value="">{t('allCommodities')}</option>
              {catalog.data.map(commodity => <option key={commodity.id} value={commodity.id}>{commodityName(commodity, language)}</option>)}
            </select>
          </div>
        </div>
      )}
      <LoadState resource={history} />
      {history.data && !history.data.items.length && <p>{t('emptyStockHistory')}</p>}
      {!!history.data?.items.length && (
        <DataTable label={t('stockHistory')} dense><thead><tr><th scope="col">{t('commodity')}</th><th scope="col">{t('stockMovementType')}</th>
            <th scope="col">{t('quantityChange')}</th><th scope="col">{t('balance')}</th>
            <th scope="col">{t('stockReason')}</th><th scope="col">{t('recordedAt')}</th></tr></thead>
            <tbody>{history.data.items.map(row => <tr key={row.id}>
              <th scope="row">{commodityName(row.commodity, language)}</th>
              <td>{t(row.kind)}</td>
              <td>{quantityText(row.quantity_delta, row.commodity.unit, language, t)}</td>
              <td>{quantityText(row.balance_after, row.commodity.unit, language, t)}</td>
              <td>{row.reason || t('DISTRIBUTION')}</td>
              <td>{operationDate(row.created_at, language)}</td>
            </tr>)}</tbody>
          </DataTable>
      )}
      {history.data && <InventoryPager page={historyPage} setPage={setHistoryPage} more={history.data.has_more} />}
    </>
  )
}

export function ShopInventoryPage() {
  return <OperatorShop title="inventory">{id => <ShopInventory shopId={id} key={id} />}</OperatorShop>
}

export function AllocateEntitlementsPage() {
  const { shopId, customerId } = useParams()
  const { session } = useAuth()
  const { language, t } = useLanguage()
  const [month, setMonth] = useState(() => collectionDate().slice(0, 7))
  const endpoint = `/shops/${encodeURIComponent(shopId)}/customers/${encodeURIComponent(customerId)}/allocations`
  const resource = useResourceQuery(month ? `${endpoint}?month=${month}-01` : null, readBooking)
  const catalog = useCommodityChoices()
  const action = useInventoryAction()

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (await action.submit(endpoint, {
      commodity_id: form.get('commodity_id'), month: `${month}-01`, allocated_quantity: form.get('quantity'),
    }, 'put')) resource.retry()
  }

  return (
    <Panel>
      <h1>{t('manageEntitlements')}</h1>
      <Link className="action-link" to={`${rolePaths[session.account.role]}/customers`}>{t('shopCustomers')}</Link>
      <form className="auth-form customer-form" onSubmit={submit}>
        <label htmlFor="allocation-month">{t('entitlementMonth')}</label>
        <input id="allocation-month" type="month" value={month} required onChange={event => setMonth(event.target.value)} />
        <LoadState resource={catalog} />
        {catalog.data && <CommoditySelect items={catalog.data} id="allocation-commodity" />}
        <label htmlFor="allocation-quantity">{t('allocated')}</label>
        <input id="allocation-quantity" name="quantity" type="number" step="0.001" min="0" required />
        <InventoryFeedback action={action} />
        <Button disabled={action.pending || !catalog.data?.length || resource.status !== 'ready'}>{t('save')}</Button>
      </form>
      {month && <LoadState resource={resource} />}
      {resource.data?.items.length === 0 && <p>{t('noEntitlements')}</p>}
      {!!resource.data?.items.length && (
        <dl className="quantity-list section-top">
          {resource.data.items.map(item => <div key={item.commodity_id}>
            <dt>{commodityName(item, language)}</dt>
            <dd>{quantityText(item.allocated_quantity, item.unit, language, t)} · {t('remaining')} {quantityText(item.remaining_quantity, item.unit, language, t)}</dd>
          </div>)}
        </dl>
      )}
    </Panel>
  )
}
