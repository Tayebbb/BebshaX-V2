import { useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'
import { createTranslator, loadBangla, type BanglaMessages, type Language } from './i18n'
import { I18nContext, ThemeContext, type Theme } from './contexts'
import { applyDocumentSeo } from './seo/apply'

function getInitialTheme(): Theme {
  const queryState = new URLSearchParams(window.location.search).get('state')
  if (queryState?.startsWith('dark')) return 'dark'
  if (queryState?.startsWith('light')) return 'light'
  const queryTheme = new URLSearchParams(window.location.search).get('theme')
  if (queryTheme === 'light' || queryTheme === 'dark') return queryTheme
  const stored = localStorage.getItem('bebshax-theme')
  if (stored === 'light' || stored === 'dark') return stored
  return 'dark'
}

export function AppProviders({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(getInitialTheme)
  const [language, setLanguageState] = useState<Language>(() => {
    const queryState = new URLSearchParams(window.location.search).get('state')
    if (queryState?.endsWith('-bn')) return 'bn'
    if (queryState?.endsWith('-en')) return 'en'
    const queryLanguage = new URLSearchParams(window.location.search).get('lang')
    if (queryLanguage === 'en' || queryLanguage === 'bn') return queryLanguage
    return localStorage.getItem('bebshax-language') === 'bn' ? 'bn' : 'en'
  })
  // The Bangla strings are fetched on demand. Until they arrive the page is
  // set in English, and the translator picks them up as soon as they land.
  const [banglaMessages, setBanglaMessages] = useState<BanglaMessages>()

  useEffect(() => {
    if (language !== 'bn' || banglaMessages) return
    let live = true
    void loadBangla().then(loaded => {
      if (!live) return
      setBanglaMessages(loaded)
    })
    return () => { live = false }
  }, [language, banglaMessages])

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('bebshax-theme', theme)
  }, [theme])

  useLayoutEffect(() => {
    document.documentElement.lang = language
    document.documentElement.dataset.language = language
    // The public pages carry their own search title, description and
    // canonical URL per language; the workspace keeps the app title.
    if (!applyDocumentSeo(window.location.pathname, language)) {
      document.title = createTranslator(language, banglaMessages)('app.documentTitle')
    }
    localStorage.setItem('bebshax-language', language)
  }, [language, banglaMessages])


  const themeValue = useMemo(() => ({
    theme,
    setTheme: (value: Theme) => setThemeState(value),
  }), [theme])

  const i18nValue = useMemo(() => ({
    language,
    setLanguage: (value: Language) => setLanguageState(value),
    t: createTranslator(language, banglaMessages),
  }), [language, banglaMessages])


  return (
    <ThemeContext.Provider value={themeValue}>
      <I18nContext.Provider value={i18nValue}>{children}</I18nContext.Provider>
    </ThemeContext.Provider>
  )
}
