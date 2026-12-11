import { createContext, useContext, useEffect, useState } from 'react'
import { Laptop, Moon, Sun } from 'lucide-react'
import { useLanguage } from './language'
import { IconButton } from '../components/ui'

const ThemeContext = createContext(null)
const modes = ['system', 'light', 'dark']
const icons = { system: Laptop, light: Sun, dark: Moon }

export function ThemeProvider({ children }) {
  const [mode, setMode] = useState(() => {
    try {
      const saved = localStorage.getItem('fps-theme')
      return modes.includes(saved) ? saved : 'system'
    } catch {
      return 'system'
    }
  })
  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    function apply() {
      document.documentElement.dataset.theme = mode === 'system' ? (media.matches ? 'dark' : 'light') : mode
    }
    apply()
    media.addEventListener('change', apply)
    try { localStorage.setItem('fps-theme', mode) } catch { /* Preferences still apply in this tab. */ }
    return () => media.removeEventListener('change', apply)
  }, [mode])
  return <ThemeContext.Provider value={{ mode, setMode }}>{children}</ThemeContext.Provider>
}

export function ThemeToggle() {
  const { mode, setMode } = useContext(ThemeContext)
  const { t } = useLanguage()
  const Icon = icons[mode]
  const next = modes[(modes.indexOf(mode) + 1) % modes.length]
  return <IconButton label={t(`theme_${next}`)} onClick={() => setMode(next)}><Icon size={20} strokeWidth={1.75} /></IconButton>
}
