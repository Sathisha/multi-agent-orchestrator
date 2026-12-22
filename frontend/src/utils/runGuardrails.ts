// Wording for the list of guardrail checks of a run.

import type { RunGuardrailDecision } from '../api/guardrails'

export type GuardrailOutcome = 'allowed' | 'redacted' | 'dropped' | 'blocked' | 'check failed'

type Decision = Pick<RunGuardrailDecision, 'stage' | 'action' | 'failed_closed'>

/** What the check meant for the run. An unsafe document, memory or tool result is dropped and the run goes on. */
export const guardrailOutcome = (d: Decision): GuardrailOutcome => {
    if (d.failed_closed) return 'check failed'
    if (d.action === 'allow') return 'allowed'
    if (d.action === 'redact') return 'redacted'
    return d.stage === 'context' ? 'dropped' : 'blocked'
}

/** Turn a check's label, such as `tool_result:search[0]`, into readable text. */
export const describeCheckedItem = (label: string): string => {
    const [, name, index] = /^(.*?)(?:\[(\d+)\])?$/.exec(label) as RegExpExecArray
    const number = index === undefined ? '' : ` ${Number(index) + 1}`
    if (name === 'user_message') return 'User message'
    if (name === 'chat_history') return 'Chat history'
    if (name === 'model_response') return 'Answer'
    if (name === 'rag_document') return `Document${number}`
    if (name === 'memory') return `Memory${number}`
    if (name.startsWith('tool_result:')) return `Result of ${name.slice('tool_result:'.length)}`
    return label || 'Content'
}

/** "4 checks, all allowed" or "4 checks, 1 redacted, 1 dropped". */
export const summarizeDecisions = (decisions: Decision[]): string => {
    const checks = `${decisions.length} ${decisions.length === 1 ? 'check' : 'checks'}`
    const outcomes = decisions.map(guardrailOutcome)
    const notable = (['blocked', 'check failed', 'dropped', 'redacted'] as const)
        .map(outcome => ({ outcome, count: outcomes.filter(o => o === outcome).length }))
        .filter(({ count }) => count > 0)
        .map(({ outcome, count }) => `${count} ${outcome}`)
    return notable.length ? `${checks}, ${notable.join(', ')}` : `${checks}, all allowed`
}
