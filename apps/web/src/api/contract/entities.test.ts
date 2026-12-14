import { describe, expect, it } from 'vitest'
import { z } from 'zod'
import { resourceId } from './entities'

/**
 * The identifier schema is used on every record the application reads, and
 * the shape it accepts is part of the contract. These checks pin both the
 * values it accepts and the type it infers, because the inferred type is
 * what gives the record fields their literal prefix.
 */
describe('resourceId', () => {
  it('accepts an identifier with the right prefix', () => {
    expect(resourceId('clm').safeParse('clm_abc123').success).toBe(true)
    expect(resourceId('run').safeParse('run_DemoEN').success).toBe(true)
    expect(resourceId('ws').safeParse('ws_1a2b3c').success).toBe(true)
  })

  it('rejects an identifier with the wrong prefix', () => {
    expect(resourceId('clm').safeParse('run_abc123').success).toBe(false)
    expect(resourceId('clm').safeParse('clm_').success).toBe(false)
    expect(resourceId('clm').safeParse('clm').success).toBe(false)
  })

  it('rejects an identifier with characters outside the allowed set', () => {
    expect(resourceId('clm').safeParse('clm_abc-123').success).toBe(false)
    expect(resourceId('clm').safeParse('clm_abc 123').success).toBe(false)
    expect(resourceId('clm').safeParse('clm_abc.def').success).toBe(false)
  })

  it('infers the literal prefix so the record fields keep their type', () => {
    const identifier = resourceId('clm')
    type Inferred = z.infer<typeof identifier>
    const accepted: Inferred = 'clm_abc123'
    expect(accepted).toBe('clm_abc123')
  })
})
