import { createContext, useContext, useEffect, useState } from 'react'

const Preferences = createContext(null)

function initialPreferences() {
  try {
    const saved = JSON.parse(localStorage.getItem('fps-accessibility') || '{}')
    return { largeText: saved?.largeText === true, lowData: saved?.lowData === true }
  } catch {
    return { largeText: false, lowData: false }
  }
}

export function PreferencesProvider({ children }) {
  const [preferences, setPreferences] = useState(initialPreferences)
  const [installPrompt, setInstallPrompt] = useState(null)
  const [installed, setInstalled] = useState(() =>
    window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true)

  useEffect(() => {
    document.documentElement.dataset.largeText = String(preferences.largeText)
    document.documentElement.dataset.lowData = String(preferences.lowData)
    try {
      localStorage.setItem('fps-accessibility', JSON.stringify(preferences))
    } catch { /* Use session preferences when storage is unavailable. */ }
  }, [preferences])

  useEffect(() => {
    function available(event) {
      event.preventDefault()
      setInstallPrompt(event)
    }
    function completed() {
      setInstalled(true)
      setInstallPrompt(null)
    }
    window.addEventListener('beforeinstallprompt', available)
    window.addEventListener('appinstalled', completed)
    return () => {
      window.removeEventListener('beforeinstallprompt', available)
      window.removeEventListener('appinstalled', completed)
    }
  }, [])

  function setPreference(name, enabled) {
    setPreferences(current => ({ ...current, [name]: enabled }))
  }

  async function install() {
    if (!installPrompt) return
    setInstallPrompt(null)
    await installPrompt.prompt()
    const result = await installPrompt.userChoice
    if (result.outcome === 'accepted') setInstalled(true)
  }

  return <Preferences.Provider value={{ ...preferences, setPreference, canInstall: Boolean(installPrompt), installed, install }}>
    {children}
  </Preferences.Provider>
}

export function usePreferences() {
  return useContext(Preferences)
}
