import { api } from './typed'
import type { Schemas } from './typed'

export type RunGuardrailDecision = Schemas['GuardrailDecisionResponse']
export type RunKind = 'agent' | 'workflow'

/** Every guardrail check of one agent or workflow run, in the order they ran. */
export const getRunGuardrails = async (kind: RunKind, executionId: string): Promise<RunGuardrailDecision[]> => {
    const options = { path: { execution_id: executionId } }
    const response = kind === 'agent'
        ? await api.get('/api/v1/agent-executor/executions/{execution_id}/guardrails', options)
        : await api.get('/api/v1/chains/executions/{execution_id}/guardrails', options)
    return response.decisions
}
