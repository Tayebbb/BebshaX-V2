import { z } from 'zod'

export const ErrorCodeSchema = z.enum([
  'UNAUTHENTICATED', 'NOT_FOUND', 'VALIDATION_FAILED', 'POLICY_REFUSED', 'VERSION_CONFLICT', 'INVALID_STATE',
  'ACTIVE_RUN_EXISTS', 'READ_ONLY_WORKSPACE', 'RATE_LIMITED', 'PAYLOAD_TOO_LARGE', 'SOURCE_FETCH_BLOCKED',
  'INTERNAL', 'UNAVAILABLE',
])
export type ErrorCode = z.infer<typeof ErrorCodeSchema>
export const ErrorDetailSchema = z.looseObject({ field: z.string(), issue: z.string() })
export type ErrorDetail = z.infer<typeof ErrorDetailSchema>
export const ErrorEnvelopeSchema = z.object({
  error: z.object({
    code: ErrorCodeSchema, message: z.string(), details: z.array(ErrorDetailSchema),
    request_id: z.string(), retry_after_s: z.number().nonnegative().nullable(),
  }),
})
export type ErrorEnvelope = z.infer<typeof ErrorEnvelopeSchema>
export const PageQuerySchema = z.object({ limit: z.int().min(1).max(100).optional(), cursor: z.string().min(1).optional() })
export type PageQuery = z.infer<typeof PageQuerySchema>
export const page = <T extends z.ZodType>(item: T) => z.object({
  items: z.array(item), next_cursor: z.string().nullable(),
})
export type Page<T> = { items: T[]; next_cursor: string | null }
