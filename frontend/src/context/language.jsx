import { createContext, useContext, useEffect, useState } from 'react'
import { messages } from '../utils/messages'

const LanguageContext = createContext(null)

export function LanguageProvider({ children }) {
  const [language, setLanguage] = useState(() => {
    try {
      return localStorage.getItem('fps-language') === 'ta' ? 'ta' : 'en'
    } catch {
      return 'en'
    }
  })

  useEffect(() => {
    document.documentElement.lang = language
    document.title = messages[language].brand
    try {
      localStorage.setItem('fps-language', language)
    } catch {
      // This session still supports switching when persistent storage is unavailable.
    }
  }, [language])

  const t = key => messages[language][key]

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  )
}

export function useLanguage() {
  return useContext(LanguageContext)
}
