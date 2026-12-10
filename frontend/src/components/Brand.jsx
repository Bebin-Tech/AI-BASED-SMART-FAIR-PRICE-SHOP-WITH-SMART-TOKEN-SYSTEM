import { useLanguage } from '../context/language'

export function Brand() {
  const { t } = useLanguage()
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
      <div>
        <span className="brand-name">{t('brand')}</span>
        <span className="brand-service">{t('publicService')}</span>
      </div>
    </div>
  )
}
