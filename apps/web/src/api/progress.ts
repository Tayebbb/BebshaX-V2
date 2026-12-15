import { useEffect } from 'react'
import { knownRunEvent } from './contract/event-reader.ts'
import type { ClientRunEvent, Run } from './contract'
import { useGetRun, useStreamRunEvents } from './hooks'
import { asAppError, canRetry } from './errors'

const active = new Set<Run['status']>(['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'])
export const isRunActive = (run: Run) => active.has(run.status)

// ASSUMPTION(A-017, COVERAGE E11–E17). Retrying execution starts a new Run where redrafting may help.
export const canStartReplacement = (run: Run) => run.mode !== 'REPLAY' && new Set<Run['status']>([
  'CANCELLED', 'BUDGET_EXCEEDED', 'FAILED_PROVIDER', 'FAILED_LLM_OUTPUT', 'FAILED_INTERNAL', 'FAILED_INSUFFICIENT_DATA',
]).has(run.status)

export function progressAnchor(snapshot: Run, replay = false) {
  if (snapshot.mode === 'REPLAY') return replay ? 0 : undefined
  return isRunActive(snapshot) ? snapshot.last_seq : undefined
}

export function applyProgress(snapshot: Run, events: ClientRunEvent[], replay = false) {
  const run = { ...snapshot, node_states: { ...snapshot.node_states }, usage: { ...snapshot.usage } }
  let panel: { completed: number; total: number; invalid: number } | undefined
  const known = []
  const seen = new Set<string>()
  let position = 0
  for (const frame of events) {
    if (frame.run_id !== snapshot.id || frame.seq <= position || seen.has(frame.id)) continue
    position = frame.seq
    seen.add(frame.id)
    const event = knownRunEvent(frame)
    if (!event) continue
    known.push(event)
    if (event.type === 'panel.progress') panel = event.payload
    if (!replay && event.seq <= snapshot.last_seq) continue
    switch (event.type) {
      case 'run.status_changed': run.status = event.payload.to; break
      case 'run.failed': run.failure = event.payload.failure; break
      case 'model.degraded': run.degraded = true; break
      case 'budget.updated':
        run.usage.used_calls = event.payload.used_calls
        run.usage.used_tokens = event.payload.used_tokens
        break
      case 'node.started': run.node_states[event.node] = 'RUNNING'; break
      case 'node.completed': run.node_states[event.node] = 'COMPLETED'; break
      case 'node.failed': run.node_states[event.node] = 'FAILED'; break
    }
  }
  return { run, panel, events: known }
}

export function useRunProgress(runId: Run['id'], options: { enabled?: boolean; replay?: boolean } = {}) {
  const snapshot = useGetRun({ path: { id: runId } }, { enabled: options.enabled })
  // The anchor is derived from the snapshot, and it is derived during the
  // render rather than kept in a state.
  //
  // It used to be kept in a state and written during the render, which React
  // answers by rendering the component again before it commits. The whole
  // route tree is below this component, so the screen's own content was
  // rendered twice for the first commit, and the screen's largest contentful
  // paint waited for the second of the two.
  //
  // The anchor only depends on the snapshot and on the identity of the
  // scope, and a state that is written during the render is not a state that
  // the reader can change, so it is derived here instead.
  const seq = snapshot.data && !snapshot.error ? progressAnchor(snapshot.data, options.replay) : undefined
  const stream = useStreamRunEvents({ path: { id: runId }, query: { after_seq: seq ?? 0 } }, {
    enabled: options.enabled !== false && seq !== undefined && !snapshot.error,
  })
  const streamError = stream.error ? asAppError(stream.error) : undefined
  const reconnect = stream.refetch
  useEffect(() => {
    if (options.enabled === false || !canRetry(streamError)) return
    const resume = () => { void reconnect() }
    window.addEventListener('online', resume)
    return () => window.removeEventListener('online', resume)
  }, [streamError, reconnect, options.enabled])
  const retry = () => {
    if (snapshot.error || seq === undefined) void snapshot.refetch()
    else void stream.refetch()
  }
  const view = snapshot.data && !snapshot.error
    ? applyProgress(snapshot.data, stream.data ?? [], Boolean(options.replay && snapshot.data.mode === 'REPLAY'))
    : undefined
  return { snapshot, view, streamError, streaming: stream.isFetching, retry }
}
