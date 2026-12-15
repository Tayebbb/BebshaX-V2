const AUTH_PATHS = ['/signin', '/signup']

/** The page to open after sign-in. Only a path inside this site is accepted, so a link cannot send a person elsewhere. */
export function nextPath(search: string): string {
  const next = new URLSearchParams(search).get('next')
  if (!next?.startsWith('/')) return '/studies'
  try {
    const url = new URL(next, 'https://site.invalid')
    if (url.origin !== 'https://site.invalid' || AUTH_PATHS.includes(url.pathname.replace(/\/+$/, ''))) return '/studies'
    return url.pathname + url.search + url.hash
  } catch { return '/studies' }
}

export const signInPath = (from: string) => `/signin?next=${encodeURIComponent(from)}`
