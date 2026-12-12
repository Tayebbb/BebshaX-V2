import { parseApiConfig } from './config.ts'
import { createHttpAdapter, type TokenProvider } from './http-adapter.ts'
import type { Api } from './interfaces.ts'
import { createMockAdapter, type MockOptions } from './mock-adapter.ts'

export function createApiClient(options: { getToken?: TokenProvider; mock?: MockOptions } = {}):
  { mode: 'mock' | 'live'; api: Api; dispose: () => void } {
  const config = parseApiConfig(import.meta.env)
  if (config.mode === 'mock') {
    const api = createMockAdapter(options.mock)
    return { mode: config.mode, api, dispose: api.dispose }
  }
  if (!options.getToken) throw new Error('A Firebase token provider is required in live API mode.')
  return { mode: config.mode, api: createHttpAdapter({ baseUrl: config.baseUrl, getToken: options.getToken }), dispose: () => {} }
}
