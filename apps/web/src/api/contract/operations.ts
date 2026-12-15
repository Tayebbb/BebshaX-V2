import { z } from 'zod'
import { page, PageQuerySchema } from './common.ts'
import * as e from './entities.ts'
import { RunEventSchema, RunStatusSchema } from './events.generated.ts'
import type { ClientRunEvent } from './event-reader.ts'

const UUID = z.uuid()
const Unchanged = z.undefined()
const study = z.object({ id: e.resourceId('std') })
const run = z.object({ id: e.resourceId('run') })
const version = z.object({ 'If-Match': e.VersionSchema })
const idempotent = z.object({ 'Idempotency-Key': UUID })

// ASSUMPTION(A-005, COVERAGE E02)
export const StudyListQuerySchema = PageQuerySchema.extend({
  search: z.string().trim().max(120).optional(),
  status: RunStatusSchema.optional(), lang: e.LanguageSchema.optional(),
  sort: z.enum(['created_at', 'updated_at', 'title']).optional(),
})
// ASSUMPTION(A-009, COVERAGE E20)
export const ClaimListQuerySchema = PageQuerySchema.extend({
  type: e.ClaimTypeSchema.optional(), support: e.SupportSchema.optional(),
  robustness: e.RobustnessSchema.optional(), section: e.SectionSchema.optional(),
})
// ASSUMPTION(A-008, COVERAGE E22)
export const PanelQuerySchema = PageQuerySchema.extend({ persona_id: e.resourceId('per').optional() })
export const PanelResponseQuerySchema = PanelQuerySchema.extend({
  scenario_id: e.resourceId('scn').optional(), variant: e.VariantSchema.optional(),
})
// ASSUMPTION(A-012, planning/06 §5)
export const EventQuerySchema = z.object({
  after_seq: z.int().nonnegative().optional(), speed: z.number().positive().max(16).optional(),
})
export const EventHeadersSchema = z.object({
  'Last-Event-ID': z.string().regex(/^run_[0-9A-Za-z]+:[1-9][0-9]*$/).optional(),
})

type Definition = {
  method: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  route: string
  response: z.ZodType
  path?: z.ZodObject
  query?: z.ZodObject
  body?: z.ZodType
  headers?: z.ZodObject
  status?: number
  media?: 'text/event-stream' | 'text/markdown'
  public?: true
}

export const operations = {
  getMe: { method: 'GET', route: '/v1/me', response: e.MeSchema },
  listStudies: { method: 'GET', route: '/v1/workspaces/{ws}/studies', path: z.object({ ws: e.resourceId('ws') }), query: StudyListQuerySchema, response: page(e.StudySummarySchema) },
  createStudy: { method: 'POST', route: '/v1/workspaces/{ws}/studies', path: z.object({ ws: e.resourceId('ws') }), body: e.StudyCreateSchema, response: e.StudySchema, status: 201 },
  getStudy: { method: 'GET', route: '/v1/studies/{id}', path: study, response: e.StudySchema },
  patchStudy: { method: 'PATCH', route: '/v1/studies/{id}', path: study, headers: version, body: e.StudyPatchSchema, response: e.StudySchema },
  // ASSUMPTION(A-007, docs/DATA_AND_API §HTTP)
  deleteStudy: { method: 'DELETE', route: '/v1/studies/{id}', path: study, headers: version, response: Unchanged, status: 204 },

  createSource: { method: 'POST', route: '/v1/studies/{id}/sources', path: study, body: e.SourceCreateSchema, response: e.SourceSchema, status: 202 },
  listSources: { method: 'GET', route: '/v1/studies/{id}/sources', path: study, query: PageQuerySchema, response: page(e.SourceSchema) },
  deleteSource: { method: 'DELETE', route: '/v1/sources/{id}', path: z.object({ id: e.resourceId('src') }), response: Unchanged, status: 204 },
  getSourceChunk: { method: 'GET', route: '/v1/sources/{id}/chunks/{chunk_id}', path: z.object({ id: e.resourceId('src'), chunk_id: e.resourceId('chk') }), response: e.SourceChunkSchema },

  createRun: { method: 'POST', route: '/v1/studies/{id}/runs', path: study, headers: idempotent, body: e.RunCreateSchema, response: e.RunSchema, status: 202 },
  listRuns: { method: 'GET', route: '/v1/studies/{id}/runs', path: study, query: PageQuerySchema, response: page(e.RunSummarySchema) },
  getRun: { method: 'GET', route: '/v1/runs/{id}', path: run, response: e.RunSchema },
  approveRun: { method: 'POST', route: '/v1/runs/{id}:approve', path: run, headers: idempotent, body: e.RunApproveSchema, response: e.RunSchema, status: 202 },
  cancelRun: { method: 'POST', route: '/v1/runs/{id}:cancel', path: run, headers: idempotent, response: e.RunSchema, status: 202 },
  replayRun: { method: 'POST', route: '/v1/runs/{id}:replay', path: run, headers: idempotent, response: e.RunSchema, status: 201 },
  streamRunEvents: { method: 'GET', route: '/v1/runs/{id}/events', path: run, query: EventQuerySchema, headers: EventHeadersSchema, response: RunEventSchema, media: 'text/event-stream' },

  getBrief: { method: 'GET', route: '/v1/runs/{id}/brief', path: run, response: e.BriefSchema },
  getBriefMarkdown: { method: 'GET', route: '/v1/runs/{id}/brief.md', path: run, response: z.string(), media: 'text/markdown' },
  listClaims: { method: 'GET', route: '/v1/runs/{id}/claims', path: run, query: ClaimListQuerySchema, response: page(e.ClaimSchema) },
  getClaim: { method: 'GET', route: '/v1/claims/{id}', path: z.object({ id: e.resourceId('clm') }), response: e.ClaimDetailSchema },
  listPanel: { method: 'GET', route: '/v1/runs/{id}/panel', path: run, query: PanelQuerySchema, response: page(e.PanelMemberSchema) },
  getPanelStats: { method: 'GET', route: '/v1/runs/{id}/panel/stats', path: run, response: e.PanelStatsSchema },
  listPanelResponses: { method: 'GET', route: '/v1/runs/{id}/panel/responses', path: run, query: PanelResponseQuerySchema, response: page(e.PanelResponseSchema) },
  createInterview: { method: 'POST', route: '/v1/runs/{id}/personas/{pid}/interviews', path: z.object({ id: e.resourceId('run'), pid: e.resourceId('per') }), body: e.InterviewCreateSchema, response: e.InterviewSchema, status: 201 },
  createInterviewTurn: { method: 'POST', route: '/v1/interviews/{iid}/turns', path: z.object({ iid: e.resourceId('int') }), body: e.InterviewTurnCreateSchema, response: e.InterviewTurnSchema },
  // ASSUMPTION(A-004, COVERAGE E27). Static page stays public, API uses v1 authentication.
  getAbout: { method: 'GET', route: '/v1/about', query: z.object({ lang: e.LanguageSchema.optional() }), response: e.AboutSchema },
  getHealth: { method: 'GET', route: '/healthz', response: e.HealthSchema, public: true },
  getReadiness: { method: 'GET', route: '/readyz', response: e.ReadinessSchema, public: true },
} as const satisfies Record<string, Definition>

export type Operation = keyof typeof operations
export type OperationDefinition = Definition
type Field<T, Key extends string, Optional extends boolean = false> =
  T extends Record<Key, infer S extends z.ZodType> ?
    Optional extends true ? { [K in Key]?: z.input<S> } : { [K in Key]: z.input<S> } : unknown
type Headers<T> = T extends { headers: infer S extends z.ZodType }
  ? {} extends z.input<S> ? { headers?: z.input<S> } : { headers: z.input<S> }
  : unknown
type Simplify<T> = { [K in keyof T]: T[K] }
type Request<T> = Simplify<Field<T, 'path'> & Field<T, 'query', true> & Field<T, 'body'> & Headers<T>>
export type ApiRequest<K extends Operation> = Request<(typeof operations)[K]>
export type ApiResponse<K extends Operation> = K extends 'streamRunEvents'
  ? AsyncIterable<ClientRunEvent> : z.infer<(typeof operations)[K]['response']>

export type StudyListQuery = z.infer<typeof StudyListQuerySchema>
export type ClaimListQuery = z.infer<typeof ClaimListQuerySchema>
export type PanelQuery = z.infer<typeof PanelQuerySchema>
export type PanelResponseQuery = z.infer<typeof PanelResponseQuerySchema>
export type EventQuery = z.infer<typeof EventQuerySchema>
export type EventHeaders = z.infer<typeof EventHeadersSchema>
