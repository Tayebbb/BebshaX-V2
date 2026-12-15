import { z } from 'zod'
import { displayEnum } from './display-enum.ts'
import {
  NodeSchema, RunEventEnvelopeSchema, RunModeSchema, runEventSchemas, type KnownRunEvent, type RunEventType,
} from './events.generated.ts'

// ASSUMPTION(A-015, planning/06 §7). Canonical producers still use strict RunEventSchema.
export const ClientRunEventSchema = RunEventEnvelopeSchema.strip().extend({
  mode: displayEnum(RunModeSchema.options),
  node: displayEnum(NodeSchema.options).nullable(),
}).refine(event => event.id === event.run_id + ':' + event.seq, { path: ['id'], message: 'Event ID must match run_id and seq' })
export type ClientRunEvent = z.infer<typeof ClientRunEventSchema>

/** Returns undefined for an unknown type or payload the installed client cannot interpret. */
export function knownRunEvent(event: ClientRunEvent): KnownRunEvent | undefined {
  if (!Object.hasOwn(runEventSchemas, event.type)) return undefined
  return runEventSchemas[event.type as RunEventType].safeParse(event).data
}
