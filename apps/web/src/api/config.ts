export type ApiConfig = { mode: 'mock' } | { mode: 'live'; baseUrl: string }

// ASSUMPTION(A-013, Phase 3 integration). Explicit mode prevents accidental live calls.
export function parseApiConfig(env: Record<string, unknown>): ApiConfig {
  const mode = env.VITE_API_MODE
  const base = env.VITE_API_BASE_URL
  if (mode !== 'mock' && mode !== 'live') throw new Error('Set VITE_API_MODE to mock or live.')
  if (mode === 'mock' && (base === undefined || base === '')) return { mode }
  if (typeof base !== 'string' || !base) throw new Error('Set VITE_API_BASE_URL in live mode.')
  let url: URL
  try { url = new URL(base) } catch { throw new Error('VITE_API_BASE_URL must be an absolute HTTP(S) URL.') }
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || url.search || url.hash || /\/v1\/?$/.test(url.pathname)) {
    throw new Error('VITE_API_BASE_URL must be an HTTP(S) service root without credentials, query, fragment, or /v1.')
  }
  return mode === 'mock' ? { mode } : { mode, baseUrl: url.href.replace(/\/+$/, '') }
}
