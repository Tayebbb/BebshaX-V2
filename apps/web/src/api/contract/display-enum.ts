import { z } from 'zod'

/**
 * ASSUMPTION(A-015, planning/06 §7). An additive server enum can display as Other.
 *
 * This helper lives in its own module so that modules which only need the
 * display wrapper do not have to import the entity schemas. `event-reader.ts`
 * needs this wrapper for the client run event, and importing it from
 * `entities.ts` would pull every entity schema, and therefore the whole
 * schema layer, into the main bundle.
 */
export function displayEnum<const Value extends string>(values: readonly Value[]) {
  const known = new Set<string>(values)
  return z.preprocess(value => typeof value === 'string' && !known.has(value) ? 'OTHER' : value,
    z.enum([...values, 'OTHER'] as const))
}
