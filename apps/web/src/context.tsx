import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { createTranslator, type Language } from './i18n'
import { I18nContext, RoleContext, ThemeContext, type Role, type Theme } from './contexts'

function getInitialTheme(): Theme {
  const queryState = new URLSearchParams(window.location.search).get('state')
  if (queryState?.startsWith('dark')) return 'dark'
  if (queryState?.startsWith('light')) return 'light'
  const queryTheme = new URLSearchParams(window.location.search).get('theme')
  if (queryTheme === 'light' || queryTheme === 'dark') return queryTheme
  const stored = localStorage.getItem('bebshax-theme')
  if (stored === 'light' || stored === 'dark') return stored
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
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
  const [role, setRoleState] = useState<Role>(() => {
    const queryRole = new URLSearchParams(window.location.search).get('role')
    if (queryRole === 'visitor' || queryRole === 'founder' || queryRole === 'judge') return queryRole
    const stored = localStorage.getItem('bebshax-role')
    return stored === 'founder' || stored === 'judge' ? stored : 'visitor'
  })

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('bebshax-theme', theme)
  }, [theme])

  useEffect(() => {
    document.documentElement.lang = language
    document.documentElement.dataset.language = language
    localStorage.setItem('bebshax-language', language)
  }, [language])

  useEffect(() => {
    localStorage.setItem('bebshax-role', role)
  }, [role])

  const themeValue = useMemo(() => ({
    theme,
    setTheme: (value: Theme) => setThemeState(value),
  }), [theme])

  const i18nValue = useMemo(() => ({
    language,
    setLanguage: (value: Language) => setLanguageState(value),
    t: createTranslator(language),
  }), [language])

  const roleValue = useMemo(() => ({
    role,
    setRole: (value: Role) => setRoleState(value),
  }), [role])

  return (
    <ThemeContext.Provider value={themeValue}>
      <I18nContext.Provider value={i18nValue}>
        <RoleContext.Provider value={roleValue}>{children}</RoleContext.Provider>
      </I18nContext.Provider>
    </ThemeContext.Provider>
  )
}
