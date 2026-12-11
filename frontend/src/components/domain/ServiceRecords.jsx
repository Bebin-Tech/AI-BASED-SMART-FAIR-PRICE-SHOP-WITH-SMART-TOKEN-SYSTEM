import { EmptyState, StatusBadge } from '../ui'
import { useLanguage } from '../../context/language'
import { operationDate, quantityText } from '../../pages/inventory/InventoryShared'

export function DigitalReceipt({ receipt }) {
  const { language, t } = useLanguage()
  return <>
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
  </>
}

export function RecordTime({ value }) {
  const { language } = useLanguage()
  const date = new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + 'Z')
  return <time dateTime={date.toISOString()}>{new Intl.DateTimeFormat(language === 'ta' ? 'ta-IN' : 'en-IN', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
  }).format(date)}</time>
}

export function ComplaintStatus({ value }) {
  const { t } = useLanguage()
  return <StatusBadge tone={value === 'RESOLVED' ? 'success' : value === 'OPEN' ? 'attention' : 'neutral'}>
    {t(`complaint_${value}`)}
  </StatusBadge>
}

export function ComplaintTimeline({ responses }) {
  const { t } = useLanguage()
  return <>
      <h2 className="section-top">{t('complaintResponses')}</h2>
      {!responses.length && <EmptyState>{t('noComplaintResponses')}</EmptyState>}
      <ol className="service-records civic-timeline">{responses.map(reply => <li key={reply.id}>
        <div><div className="record-meta"><ComplaintStatus value={reply.status} /><RecordTime value={reply.created_at} /></div>
          <p className="record-message">{reply.message}</p></div>
      </li>)}</ol>
  </>
}
