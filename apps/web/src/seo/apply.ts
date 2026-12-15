/**
 * Keeps the live document's search metadata in step with the language the
 * reader picks. The build writes the same tags into the static documents;
 * see `metadata.ts`. This half touches the DOM, so the build plugin (which
 * runs in Node) imports only `metadata.ts`.
 */
import { pageUrl, publicPageFor, type SeoLanguage } from './metadata'

/** Sets a `<meta>` or `<link>` attribute in the live document, adding the tag if needed. */
function setTag(selector: string, create: () => HTMLElement, attribute: string, value: string) {
  let element = document.head.querySelector<HTMLElement>(selector)
  if (!element) {
    element = create()
    document.head.appendChild(element)
  }
  element.setAttribute(attribute, value)
}

const meta = (key: 'name' | 'property', name: string) => () => {
  const element = document.createElement('meta')
  element.setAttribute(key, name)
  return element
}

/**
 * Brings the live document's metadata in line with the page and language.
 *
 * Returns false for a path that is not public, or for a document that was
 * served as private, so the caller keeps its own workspace title there.
 */
export function applyDocumentSeo(pathname: string, language: SeoLanguage): boolean {
  const page = publicPageFor(pathname)
  if (!page) return false
  // A document served as private (a workspace route that redirected to the
  // landing page in the client) keeps its noindex and gains no canonical.
  const robots = document.head.querySelector('meta[name="robots"]')?.getAttribute('content') ?? ''
  if (robots.includes('noindex')) return false
  const url = pageUrl(page, language)
  document.title = page.title[language]
  setTag('meta[name="description"]', meta('name', 'description'), 'content', page.description[language])
  setTag('link[rel="canonical"]', () => Object.assign(document.createElement('link'), { rel: 'canonical' }), 'href', url)
  setTag('meta[property="og:url"]', meta('property', 'og:url'), 'content', url)
  setTag('meta[property="og:title"]', meta('property', 'og:title'), 'content', page.title[language])
  setTag('meta[property="og:description"]', meta('property', 'og:description'), 'content', page.description[language])
  setTag('meta[property="og:locale"]', meta('property', 'og:locale'), 'content', language === 'bn' ? 'bn_BD' : 'en_US')
  setTag('meta[name="twitter:title"]', meta('name', 'twitter:title'), 'content', page.title[language])
  setTag('meta[name="twitter:description"]', meta('name', 'twitter:description'), 'content', page.description[language])
  return true
}
