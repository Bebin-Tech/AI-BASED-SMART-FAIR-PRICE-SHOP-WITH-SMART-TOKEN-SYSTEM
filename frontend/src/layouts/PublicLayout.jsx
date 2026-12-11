import { Outlet } from 'react-router-dom'
import { ThemeToggle } from '../context/theme'
import { Brand } from '../components/Brand'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { useLanguage } from '../context/language'

export function PublicLayout() {
  const { t } = useLanguage()
  return (
    <div className="public-page">
      <a className="skip-link" href="#main">{t('skip')}</a>
      <header className="public-header">
        <div className="header-content"><Brand /><div className="header-actions"><ThemeToggle /><LanguageSwitch /></div></div>
      </header>
      <main className="public-main" id="main">
        <section className="welcome-panel" aria-labelledby="welcome">
          <div className="welcome-copy">
            <h2 id="welcome">{t('welcome')}</h2>
            <p>{t('welcomeDetail')}</p>
          </div>
        </section>
        <div className="form-panel"><Outlet /></div>
      </main>
    </div>
  )
}
