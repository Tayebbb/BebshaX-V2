import { createContext, useContext } from 'react'
import type { Api } from './interfaces.ts'

export type ApiContextValue = { api: Api; scope: string }
export const ApiContext = createContext<ApiContextValue | null>(null)

export function useApiContext() {
  const context = useContext(ApiContext)
  if (!context) throw new Error('API hooks require ApiProvider.')
  return context
}
