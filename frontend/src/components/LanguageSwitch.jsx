import { useLanguage } from '../context/language'

export function LanguageSwitch() {
  const { language, setLanguage, t } = useLanguage()

  return (
    <div className="language-switch" role="group" aria-label={t('editLanguage')}>
      <button type="button" lang="en" aria-pressed={language === 'en'} onClick={() => setLanguage('en')}>English</button>
      <button type="button" lang="ta" aria-pressed={language === 'ta'} onClick={() => setLanguage('ta')}>தமிழ்</button>
    </div>
  )
}
