import { parseApiConfig } from './config.ts'
import { createHttpAdapter, type TokenProvider } from './http-adapter.ts'
import type { Api } from './interfaces.ts'
import { createMockAdapter, type MockOptions } from './mock-adapter.ts'
import type { WorkspaceAccess } from './write-policy.ts'

export function createApiClient(options: {
  getToken?: TokenProvider; mock?: MockOptions; getSessionSignal?: () => AbortSignal; workspaceAccess?: WorkspaceAccess
} = {}):
  { mode: 'mock' | 'live'; api: Api; dispose: () => void } {
  const config = parseApiConfig(import.meta.env)
  if (config.mode === 'mock') {
    const api = createMockAdapter({ ...options.mock, getSessionSignal: options.getSessionSignal })
    return { mode: config.mode, api, dispose: api.dispose }
  }
  if (!options.getToken) throw new Error('A Firebase token provider is required in live API mode.')
  const { getToken, getSessionSignal, workspaceAccess } = options
  return { mode: config.mode, api: createHttpAdapter({ baseUrl: config.baseUrl, getToken, getSessionSignal, workspaceAccess }), dispose: () => {} }
}
