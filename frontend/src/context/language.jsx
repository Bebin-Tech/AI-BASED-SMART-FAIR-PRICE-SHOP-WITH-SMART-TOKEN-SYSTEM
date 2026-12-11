import { createContext, useContext, useEffect, useState } from 'react'
import { messages } from '../utils/messages'

import { civicMessages } from '../utils/civicMessages'
import { governmentMessages } from '../utils/governmentMessages'
import { engagementMessages } from '../utils/engagementMessages'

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

  const t = key => civicMessages[language][key] ?? engagementMessages[language][key] ?? governmentMessages[language][key] ?? messages[language][key]

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  )
}

export function useLanguage() {
  return useContext(LanguageContext)
}
