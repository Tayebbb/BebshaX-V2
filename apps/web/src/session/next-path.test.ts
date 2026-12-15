import { expect, it } from 'vitest'
import { nextPath, signInPath } from './next-path'

it('returns a person to the page they asked for', () => {
  expect(nextPath(new URL(signInPath('/runs/run_1/brief?lang=bn#top'), 'https://x.test').search)).toBe('/runs/run_1/brief?lang=bn#top')
  expect(nextPath('')).toBe('/studies')
})

it('refuses addresses outside the site and loops back to sign-in', () => {
  for (const next of ['https://evil.test', '//evil.test', '/\\evil.test', '/\t/evil.test', 'javascript:alert(1)', '/signin', '/signup/']) {
    expect(nextPath(`?next=${encodeURIComponent(next)}`)).toBe('/studies')
  }
})
