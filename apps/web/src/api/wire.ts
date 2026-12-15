import type { Operation } from './contract/index.ts'

/**
 * Translation between the core service's JSON and the web contract.
 *
 * The service follows contracts/openapi.yaml. The web schemas in contract/entities.ts name some of
 * the same facts differently, so without this step every live reply for the session, Studies, Sources
 * and Runs is rejected as a contract violation. Fields the service does not send stay absent: nothing
 * here invents a value that a person could read as a measurement.
 *
 * Each function leaves a record that is already in the web shape unchanged.
 */
type Json = Record<string, unknown>
const isRecord = (value: unknown): value is Json => typeof value === 'object' && value !== null && !Array.isArray(value)
const list = (value: unknown) => Array.isArray(value) ? value.filter(isRecord) : []

/** The Firebase UID in the token that authorized the request. The service verifies it; this only reads it. */
export function tokenUid(token: string | undefined): string | undefined {
  try {
    const part = token!.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
    const claims: unknown = JSON.parse(atob(part))
    return isRecord(claims) && typeof claims.sub === 'string' ? claims.sub : undefined
  } catch { return undefined }
}

function me(data: Json, uid: string | undefined): Json {
  if (!isRecord(data.user) || 'firebase_uid' in data.user) return data
  const user: Json = { ...data.user, firebase_uid: uid }
  // The service lists only the caller's own PERSONAL Workspace and the shared, ownerless DEMO one.
  const workspaces = list(data.workspaces).map(item => ({
    ...item, owner_user_id: item.kind === 'PERSONAL' ? user.id : null,
  }))
  return { ...data, user, workspaces }
}

function study(data: Json): Json {
  if (!('persona_pack' in data)) return data
  const { persona_pack, ...rest } = data
  const out: Json = { ...rest, persona_pack_id: persona_pack }
  if ('context' in data) out.context = data.context ?? ''
  if (isRecord(data.market)) {
    // An absent facet means "no limit", so the widest range the contract allows stands for it.
    const { region, age_min, age_max, occupation_keywords } = data.market
    out.market = {
      region: region ?? '', age_min: age_min ?? 18, age_max: age_max ?? 95,
      occupation_keywords: occupation_keywords ?? [],
    }
  }
  if ('scenarios' in data) {
    out.scenarios = list(data.scenarios).map(item => ({ ...item, study_id: data.id, created_at: data.created_at }))
  }
  return out
}

function run(data: Json): Json {
  const out: Json = { ...data }
  if (isRecord(data.usage) && 'calls' in data.usage) {
    const { calls, tokens_in, tokens_out } = data.usage
    out.usage = { used_calls: calls, used_tokens: Number(tokens_in) + Number(tokens_out) }
  }
  if (isRecord(data.failure)) {
    const { node, ...failure } = data.failure
    out.failure = { ...failure, message: String(failure.message).slice(0, 240), ...(node == null ? {} : { node }) }
  }
  return out
}

function source(data: Json): Json {
  if (!('error_message' in data)) return data
  const { error_message, ...rest } = data
  return {
    ...rest, uri: data.uri ?? '',
    failure: typeof error_message === 'string' ? { code: 'SOURCE_FAILED', message: error_message } : null,
  }
}

const records: Partial<Record<Operation, (data: Json) => Json>> = {
  listStudies: study, createStudy: study, getStudy: study, patchStudy: study,
  createSource: source, listSources: source,
  createRun: run, listRuns: run, getRun: run, approveRun: run, cancelRun: run, replayRun: run,
}

export function fromWire(operation: Operation, data: unknown, uid?: string): unknown {
  if (!isRecord(data)) return data
  if (operation === 'getMe') return me(data, uid)
  const translate = records[operation]
  if (!translate) return data
  return Array.isArray(data.items)
    ? { ...data, items: data.items.map(item => isRecord(item) ? translate(item) : item) }
    : translate(data)
}

export function toWire(operation: Operation, body: unknown): unknown {
  if ((operation !== 'createStudy' && operation !== 'patchStudy') || !isRecord(body) || !('persona_pack_id' in body)) return body
  const { persona_pack_id, ...rest } = body
  return { ...rest, persona_pack: persona_pack_id }
}

/**
 * Study summaries carry only the latest Run's status, while the screens link to that Run. The Run is
 * read for the Studies that have one.
 */
export async function withLatestRuns(data: unknown, latest: (studyId: string) => Promise<unknown>): Promise<unknown> {
  if (!isRecord(data) || !Array.isArray(data.items)) return data
  const items = await Promise.all(data.items.map(async item => {
    if (!isRecord(item) || !('latest_run_status' in item)) return item
    return { ...item, latest_run: item.latest_run_status === null ? null : await latest(String(item.id)) }
  }))
  return { ...data, items }
}
