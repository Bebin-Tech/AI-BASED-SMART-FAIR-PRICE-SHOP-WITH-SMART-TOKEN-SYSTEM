import { Panel } from '../../components/ui'
import { useEffect } from 'react'
import { useLanguage } from '../../context/language'
import { useResourceQuery } from '../../hooks/useCustomerQuery'
import { readBooking } from '../../services/bookings'
import { LoadState } from '../customer/CustomerRecords'

const sourceLabels = { fallback: 'waitSourceFallback', recorded: 'waitSourceRecorded', simulated: 'waitSourceSimulated' }
const congestionLabels = { LOW: 'congestionLow', MODERATE: 'congestionModerate', HIGH: 'congestionHigh' }

export function WaitEstimate({ tokenId }) {
  const { language, t } = useLanguage()
  const resource = useResourceQuery(`/customer/bookings/${tokenId}/wait-estimate`, readBooking)
  const { retry } = resource
  useEffect(() => {
    const interval = window.setInterval(retry, 30000)
    return () => window.clearInterval(interval)
  }, [retry])
  const estimate = resource.data
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 })
  const time = new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })

  return (
    <aside className="wait-estimate" aria-labelledby="wait-estimate-title">
      <h2 id="wait-estimate-title">{t('waitEstimate')}</h2>
      <LoadState resource={resource} />
      {estimate && (
        <>
          <p className="wait-value" role="status">{number.format(estimate.estimated_minutes)} {t('minutes')}</p>
          <dl className="quantity-list">
            <div><dt>{t('expectedStart')}</dt><dd>{time.format(new Date(estimate.service_starts_at))}</dd></div>
            <div><dt>{t('queueCongestion')}</dt><dd>{t(congestionLabels[estimate.congestion])}</dd></div>
          </dl>
          <p className="field-hint">{t(sourceLabels[estimate.source])}</p>
          {estimate.validation_error_p90_minutes !== null && (
            <p className="field-hint">{t('validationP90')} {number.format(estimate.validation_error_p90_minutes)} {t('minutes')}</p>
          )}
        </>
      )}
    </aside>
  )
}

export function WaitModelReport() {
  const { language, t } = useLanguage()
  const resource = useResourceQuery('/analytics/wait-model', readBooking)
  const data = resource.data
  const model = data?.model
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 })
  const time = new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })
  const metrics = model && [
    ['waitMae', number.format(model.mae), 'minutes'],
    ['waitRmse', number.format(model.rmse), 'minutes'],
    ['waitR2', model.r_squared === null ? t('notListed') : number.format(model.r_squared)],
    ['waitFallbackMae', number.format(model.fallback_mae), 'minutes'],
    ['validationP90', number.format(model.p90_error), 'minutes'],
  ]

  return (
    <Panel>
      <h1>{t('waitModel')}</h1>
      <LoadState resource={resource} />
      {data && (
        <>
          <p>{t('recordedWaits')}: <strong>{number.format(data.recorded_waits)}</strong></p>
          <p className="muted">{t('trainingThreshold')}: {number.format(data.minimum_training_waits)}</p>
          {!model && <p role="status">{t('waitSourceFallback')}</p>}
        </>
      )}
      {model && (
        <section className="wait-estimate" aria-labelledby="validation-title">
          <h2 id="validation-title">{t('modelValidation')}</h2>
          <p>{t(sourceLabels[model.source])}</p>
          {!model.prediction_enabled && <p>{t('waitBaselineSelected')}</p>}
          <p className="muted">{t('modelTrainedAt')}: {time.format(new Date(model.trained_at))}</p>
          <p className="muted">
            {t('trainingRows')}: {number.format(model.training_rows)} · {t('validationRows')}: {number.format(model.validation_rows)}
          </p>
          <dl className="quantity-list">
            {metrics.map(([label, value, unit]) => (
              <div key={label}><dt>{t(label)}</dt><dd>{value}{unit ? ` ${t(unit)}` : ''}</dd></div>
            ))}
          </dl>
        </section>
      )}
    </Panel>
  )
}
