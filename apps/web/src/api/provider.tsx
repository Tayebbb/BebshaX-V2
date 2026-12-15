import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ApiContext, type ApiContextValue } from './context.ts'

/** Supply a new scope when the signed-in principal or their access changes. */
export function ApiProvider({ api, scope, queryClient, children }: ApiContextValue & { queryClient: QueryClient; children: ReactNode }) {
  return <ApiContext.Provider value={{ api, scope }}>
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  </ApiContext.Provider>
}
