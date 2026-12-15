import { createContext } from 'react'
import type { Language, MessageKey } from './i18n'

export type Theme = 'light' | 'dark'
export type Role = 'visitor' | 'founder' | 'judge'

export type ThemeContextValue = {
  theme: Theme
  setTheme: (theme: Theme) => void
}

export type I18nContextValue = {
  language: Language
  setLanguage: (language: Language) => void
  t: (key: MessageKey) => string
}

export type RoleContextValue = {
  role: Role
  setRole: (role: Role) => void
}

export const ThemeContext = createContext<ThemeContextValue | null>(null)
export const I18nContext = createContext<I18nContextValue | null>(null)
export const RoleContext = createContext<RoleContextValue | null>(null)
