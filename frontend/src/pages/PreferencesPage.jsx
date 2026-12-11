import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { Button, Panel } from '../components/ui'
import { useLanguage } from '../context/language'
import { usePreferences } from '../context/preferences'

export function PreferencesPage() {
  const { t } = useLanguage()
  const { largeText, lowData, setPreference, canInstall, install, installed } = usePreferences()
  const [installError, setInstallError] = useState(false)
  return <>
    <a href="#preferences-main" className="skip-link">{t('skip')}</a>
    <header className="public-header">
      <div className="header-content"><Link to="/"><Brand /></Link><LanguageSwitch /></div>
    </header>
    <main id="preferences-main" tabIndex={-1} className="portal-content mx-auto max-w-3xl">
      <Panel>
        <h1>{t('accessibilitySettings')}</h1>
        <div className="grid gap-4">
          <label className="flex items-center gap-2"><input type="checkbox" checked={largeText}
            onChange={event => setPreference('largeText', event.target.checked)} />{t('largeText')}</label>
          <div>
            <label className="flex items-center gap-2"><input type="checkbox" checked={lowData}
              aria-describedby="low-data-help" onChange={event => setPreference('lowData', event.target.checked)} />{t('lowData')}</label>
            <p id="low-data-help" className="muted">{t('lowDataHelp')}</p>
          </div>
          <section aria-labelledby="install-title">
            <h2 id="install-title">{t('installApp')}</h2>
            {installed ? <p>{t('installedApp')}</p> : canInstall ? <Button onClick={async () => {
              setInstallError(false)
              try { await install() } catch { setInstallError(true) }
            }}>{t('installApp')}</Button> : <p>{t('installHelp')}</p>}
            {installError && <p role="alert">{t('installHelp')}</p>}
          </section>
        </div>
      </Panel>
    </main>
  </>
}
