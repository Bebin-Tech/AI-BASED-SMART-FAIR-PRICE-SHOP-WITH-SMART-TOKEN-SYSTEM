import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { AuthProvider } from './context/auth'
import { LanguageProvider } from './context/language'
import { PreferencesProvider } from './context/preferences'
import { PortalRoutes } from './routes/PortalRoutes'
import '@fontsource-variable/inter'
import '@fontsource-variable/plus-jakarta-sans'
import '@fontsource-variable/noto-sans-tamil'
import './styles/index.css'
import './styles/civic.css'

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(error => console.warn('SmartRation offline setup failed', error))
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <LanguageProvider>
        <PreferencesProvider>
          <AuthProvider>
            <PortalRoutes />
          </AuthProvider>
        </PreferencesProvider>
      </LanguageProvider>
    </BrowserRouter>
  </StrictMode>,
)
