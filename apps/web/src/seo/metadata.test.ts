import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { NOT_FOUND_PAGE, PRIVATE_PAGE, PUBLIC_PAGES, pageUrl, publicPageFor, seoHead } from './metadata'

const publicFile = (name: string) => readFileSync(new URL(`../../public/${name}`, import.meta.url), 'utf8')

describe('search metadata', () => {
  it('treats only the landing and About pages as public', () => {
    expect(publicPageFor('/')).toBe(PUBLIC_PAGES['/'])
    expect(publicPageFor('/about/')).toBe(PUBLIC_PAGES['/about'])
    for (const path of ['/studies', '/decisions', '/runs/r1/brief', '/sitemap.xml']) {
      expect(publicPageFor(path)).toBeUndefined()
    }
  })

  it('gives public pages a self canonical and hreflang pair per language', () => {
    const bn = seoHead(PUBLIC_PAGES['/about'], 'bn')
    expect(bn).toContain('<link rel="canonical" href="https://bebshax.com/about?lang=bn">')
    expect(bn).toContain('hreflang="en" href="https://bebshax.com/about"')
    expect(bn).toContain('content="index, follow"')
    expect(bn).not.toContain('noindex')
  })

  it('keeps private and not-found documents out of the index', () => {
    for (const page of [PRIVATE_PAGE, NOT_FOUND_PAGE]) {
      const head = seoHead(page)
      expect(head).toContain('noindex, nofollow')
      expect(head).not.toContain('canonical')
    }
  })

  it('lists exactly the public pages in sitemap.xml', () => {
    const locs = [...publicFile('sitemap.xml').matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1])
    const expected = Object.values(PUBLIC_PAGES).flatMap(page => [pageUrl(page, 'en'), pageUrl(page, 'bn')])
    expect(locs.sort()).toEqual(expected.sort())
  })

  it('points robots.txt at the sitemap without blocking the public pages', () => {
    const robots = publicFile('robots.txt')
    expect(robots).toContain('Sitemap: https://bebshax.com/sitemap.xml')
    expect(robots).not.toMatch(/^Disallow: \/\s*$/m)
  })
})
