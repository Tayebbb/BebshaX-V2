import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { ResearchPlan, Run, Study, Workspace } from '../api/contract'
import { useApiContext } from '../api/context'
import { useCreateStudy } from '../api/hooks'
import { useRunActions } from '../api/run-actions'
import type { WizardDraft } from '../components/decision-wizard'

/**
 * Starting a decision from the wizard is one continuous action: create the
 * decision, start the analysis, approve the research plan the planner produced,
 * and land on the analysis overview. The founder never routes through an edit
 * form and approves the plan by hand.
 *
 * Both wizard entry points (the modal on Today and the full-page route) call
 * this hook, so the two can never drift apart.
 */

/** The planner writes the plan asynchronously, so the wizard waits for it. */
async function waitForPlan(
  read: () => Promise<Run>,
  attempts = 40,
): Promise<Run & { plan: ResearchPlan }> {
  for (let attempt = 0; attempt < attempts; attempt++) {
    const run = await read()
    if (run.plan) return run as Run & { plan: ResearchPlan }
    await new Promise(resolve => setTimeout(resolve, 150))
  }
  throw new Error('The research plan did not arrive in time.')
}

export function useStartDecision() {
  const { api } = useApiContext()
  const navigate = useNavigate()
  const create = useCreateStudy()
  const actions = useRunActions()
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<unknown>()

  async function start(draft: WizardDraft, workspaceId: Workspace['id']) {
    if (working) return
    setWorking(true)
    setError(undefined)
    const named = draft.options.map(option => option.trim()).filter(Boolean)
    try {
      const record: Study = await create.mutateAsync({
        path: { ws: workspaceId },
        body: {
          title: draft.business.trim(),
          decision_question: draft.question.trim(),
          context: `Stage: ${draft.stage}. ${draft.where.trim()}`,
          lang: 'en',
          market: {
            region: draft.where.trim(),
            age_min: 18,
            age_max: 65,
            occupation_keywords: [],
          },
          scenarios: named.map(label => ({ label, description: '' })),
        },
      })
      const run = await actions.start(record)
      if (!run) throw actions.error ?? new Error('The analysis could not start.')
      const planned = await waitForPlan(() => api.runs.getRun({ path: { id: run.id } }))
      // Approve the plan the planner produced, using the version that plan
      // carries. The run the start call returned predates the plan, so its
      // version number would fail the version check.
      const approved = await actions.approve(planned, planned.plan)
      if (!approved) throw actions.error ?? new Error('The research plan could not be approved.')
      void navigate(`/runs/${run.id}`, { replace: true })
    } catch (reason) {
      setError(reason)
    } finally {
      setWorking(false)
    }
  }

  return { start, working, error }
}
