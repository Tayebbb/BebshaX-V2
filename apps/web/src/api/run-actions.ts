import { useRef, useState } from 'react'
import type { ResearchPlan, Run, RunCreate, Study } from './contract'
import { useApproveRun, useCancelRun, useCreateRun, useReplayRun } from './hooks'
import { apiError, asAppError, canRetry, type AppError } from './errors'
import { useSession } from '../session/context'

export function useRunActions() {
  const start = useCreateRun()
  const approve = useApproveRun()
  const cancel = useCancelRun()
  const replay = useReplayRun()
  const session = useSession()
  const keys = useRef(new Map<string, string>())
  const pending = useRef(false)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<AppError>()

  async function perform(
    workspaceId: Run['workspace_id'], fingerprint: string, send: (key: string) => Promise<Run>,
  ) {
    if (pending.current) return
    setError(undefined)
    if (!session.canWrite(workspaceId)) {
      setError(apiError('READ_ONLY_WORKSPACE', 'Workspace is read-only.'))
      return
    }
    pending.current = true
    setWorking(true)
    try {
      const key = keys.current.get(fingerprint) ?? crypto.randomUUID()
      keys.current.set(fingerprint, key)
      const run = await send(key)
      keys.current.delete(fingerprint)
      return run
    } catch (reason) {
      const error = asAppError(reason)
      // Keep the key when the result is uncertain, including a broken response after a write.
      if (!canRetry(error) && error.code !== 'CONTRACT_VIOLATION') keys.current.delete(fingerprint)
      setError(error)
    } finally {
      pending.current = false
      setWorking(false)
    }
  }

  return {
    pending: working, error,
    clearError: () => setError(undefined),
    start(study: Pick<Study, 'id' | 'workspace_id'>, body: RunCreate = {}) {
      return perform(study.workspace_id, JSON.stringify(['start', study.id, body]), key => start.mutateAsync({
        path: { id: study.id }, body, headers: { 'Idempotency-Key': key },
      }))
    },
    approve(run: Run, plan: ResearchPlan) {
      const body = { plan, plan_version: run.plan_version }
      return perform(run.workspace_id, JSON.stringify(['approve', run.id, body]), key => approve.mutateAsync({
        path: { id: run.id }, body, headers: { 'Idempotency-Key': key },
      }))
    },
    cancel(run: Run) {
      return perform(run.workspace_id, `cancel/${run.id}`, key => cancel.mutateAsync({
        path: { id: run.id }, headers: { 'Idempotency-Key': key },
      }))
    },
    replay(run: Run) {
      return perform(run.workspace_id, `replay/${run.id}`, key => replay.mutateAsync({
        path: { id: run.id }, headers: { 'Idempotency-Key': key },
      }))
    },
  }
}
