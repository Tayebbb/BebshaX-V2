/**
 * Search metadata for every document the site serves.
 *
 * One table drives both sides: the build writes these tags into each route's
 * HTML document (`scripts/plugin-route-preload.ts`), so a crawler that does
 * not run JavaScript reads them, and `applyDocumentSeo` keeps them in step
 * when the reader switches language in the page.
 *
 * Only the landing page and the About page are public and indexable. Every
 * workspace screen (studies, decisions, runs, briefs) sits behind sign-in and
 * is marked `noindex, nofollow`, as is the not-found document.
 */

export type SeoLanguage = 'en' | 'bn'

export const SITE_ORIGIN = 'https://bebshax.com'
export const OG_IMAGE = `${SITE_ORIGIN}/og-image.jpg`

/** A public page: indexable, with a canonical URL per language. */
type PublicPage = {
  kind: 'public'
  /** The path of the English page. The Bangla page is the same path with `?lang=bn`. */
  path: string
  title: Record<SeoLanguage, string>
  description: Record<SeoLanguage, string>
}

/** A page that must never appear in search results. */
type PrivatePage = { kind: 'private'; title: string }

export type PageSeo = PublicPage | PrivatePage

export const PUBLIC_PAGES: Record<'/' | '/about', PublicPage> = {
  '/': {
    kind: 'public',
    path: '/',
    title: {
      en: 'BebshaX — Make the decision clear before testing',
      bn: 'বেবশাX — পরীক্ষার আগে সিদ্ধান্তটি স্পষ্ট করুন',
    },
    description: {
      en: 'Frame one business choice, compare up to three options, and read a brief that separates cited sources from clearly labelled synthetic responses.',
      bn: 'একটি ব্যবসায়িক পছন্দ ঠিক করুন, সর্বোচ্চ তিনটি বিকল্প তুলনা করুন, এবং এমন একটি সারসংক্ষেপ পড়ুন যেখানে উদ্ধৃত উৎস আর স্পষ্টভাবে চিহ্নিত সিন্থেটিক উত্তর আলাদা রাখা আছে।',
    },
  },
  '/about': {
    kind: 'public',
    path: '/about',
    title: {
      en: 'About BebshaX — How to read a brief',
      bn: 'বেবশাX সম্পর্কে — সারসংক্ষেপ কীভাবে পড়বেন',
    },
    description: {
      en: 'BebshaX is pre-research triage for early-stage founders: a bounded research plan and a brief whose claims trace to a source, a simulation or an explicit assumption.',
      bn: 'বেবশাX নতুন উদ্যোক্তাদের জন্য গবেষণার আগের বাছাই: একটি সীমিত গবেষণা পরিকল্পনা এবং এমন সারসংক্ষেপ যার প্রতিটি দাবি একটি উৎস, একটি সিমুলেশন বা একটি স্পষ্ট অনুমানে ফিরে যায়।',
    },
  },
}

export const PRIVATE_PAGE: PrivatePage = { kind: 'private', title: 'BebshaX — Workspace' }
export const SIGN_IN_PAGE: PrivatePage = { kind: 'private', title: 'Log in — BebshaX' }
export const SIGN_UP_PAGE: PrivatePage = { kind: 'private', title: 'Create your account — BebshaX' }
export const NOT_FOUND_PAGE: PrivatePage = { kind: 'private', title: 'Page not found — BebshaX' }

/** The page the path names, or undefined for a path that is not public. */
export function publicPageFor(pathname: string): PublicPage | undefined {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  return path === '/' || path === '/about' ? PUBLIC_PAGES[path] : undefined
}

/** The absolute URL of a public page in one language. */
export function pageUrl(page: PublicPage, language: SeoLanguage): string {
  const base = `${SITE_ORIGIN}${page.path}`
  return language === 'bn' ? `${base}?lang=bn` : base
}

const escape = (value: string) =>
  value.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

/**
 * The route-specific head tags, as HTML.
 *
 * The shared tags (favicons, theme colour, site name) are in `index.html`
 * itself; these are the ones that differ per document.
 */
export function seoHead(page: PageSeo, language: SeoLanguage = 'en'): string {
  if (page.kind === 'private') {
    return [
      `<title>${escape(page.title)}</title>`,
      '<meta name="robots" content="noindex, nofollow">',
    ].join('\n    ')
  }
  const title = escape(page.title[language])
  const description = escape(page.description[language])
  const url = pageUrl(page, language)
  return [
    `<title>${title}</title>`,
    `<meta name="description" content="${description}">`,
    '<meta name="robots" content="index, follow">',
    `<link rel="canonical" href="${url}">`,
    `<link rel="alternate" hreflang="en" href="${pageUrl(page, 'en')}">`,
    `<link rel="alternate" hreflang="bn" href="${pageUrl(page, 'bn')}">`,
    `<link rel="alternate" hreflang="x-default" href="${pageUrl(page, 'en')}">`,
    '<meta property="og:type" content="website">',
    `<meta property="og:url" content="${url}">`,
    `<meta property="og:title" content="${title}">`,
    `<meta property="og:description" content="${description}">`,
    `<meta property="og:locale" content="${language === 'bn' ? 'bn_BD' : 'en_US'}">`,
    `<meta property="og:locale:alternate" content="${language === 'bn' ? 'en_US' : 'bn_BD'}">`,
    `<meta name="twitter:title" content="${title}">`,
    `<meta name="twitter:description" content="${description}">`,
  ].join('\n    ')
}
