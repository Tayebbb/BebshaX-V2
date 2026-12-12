import { useContext } from 'react'
import { I18nContext, RoleContext, ThemeContext } from './contexts'

export function useTheme() {
  const value = useContext(ThemeContext)
  if (!value) throw new Error('useTheme must be used inside AppProviders')
  return value
}

export function useI18n() {
  const value = useContext(I18nContext)
  if (!value) throw new Error('useI18n must be used inside AppProviders')
  return value
}

export function useRole() {
  const value = useContext(RoleContext)
  if (!value) throw new Error('useRole must be used inside AppProviders')
  return value
}
