/**
 * Helpers for runs that guardrails stopped.
 *
 * The backend marks an agent run, or a chain execution, as `blocked` when a guardrail
 * check stops it, and puts the decision in `guardrails`:
 * - agent runs: `output_data.guardrails`
 * - chain nodes: `node_results[nodeId].guardrails` (with `blocked: true`)
 * - chat messages: `message_metadata.guardrails` (with `blocked: true`)
 * See backend/GUARDRAILS_IMPLEMENTATION.md.
 */

export interface GuardrailDecision {
    stage?: string
    label?: string
    action?: string
    categories?: string[]
    policy_version?: string
    failed_closed?: boolean
    verdicts?: Array<{ provider?: string; action?: string; categories?: string[]; reason?: string; error?: string | null }>
}

export interface BlockedInfo {
    /** One short sentence for the user. */
    summary: string
    /** Where the check ran, in plain words, if known. */
    stageLabel?: string
    /** Readable category names, if any. */
    categories: string[]
    /** True when the check itself failed (for example the classifier was down), so the run failed closed. */
    failedClosed: boolean
    policyVersion?: string
    /** The raw error message from the API, if any. */
    detail?: string
}

const STAGE_LABELS: Record<string, string> = {
    input: 'the input message',
    context: 'retrieved context or tool results',
    output: "the agent's answer",
}

export const isBlockedStatus = (status?: string | null): boolean =>
    (status || '').toLowerCase() === 'blocked'

/** Turn a category id such as `pii:email` or `suicide_self_harm` into readable text. */
export const formatGuardrailCategory = (category: string): string => {
    if (category.startsWith('pii:')) {
        return `personal data (${category.slice(4).replace(/_/g, ' ')})`
    }
    if (category === 'guardrail_unavailable') return 'guardrail check unavailable'
    return category.replace(/_/g, ' ')
}

/** Pull the guardrail decision out of an agent `output_data`, a chain node result or chat message metadata. */
export const getGuardrailDecision = (source: unknown): GuardrailDecision | null => {
    if (!source || typeof source !== 'object') return null
    const decision = (source as Record<string, unknown>).guardrails
    if (!decision || typeof decision !== 'object') return null
    return decision as GuardrailDecision
}

/** True when a chain node result or chat message metadata says the item was blocked. */
export const isBlockedRecord = (source: unknown): boolean =>
    !!source && typeof source === 'object' && (source as Record<string, unknown>).blocked === true

export const describeBlockedRun = (source?: unknown, errorMessage?: string | null): BlockedInfo => {
    const decision = getGuardrailDecision(source)
    const categories = (decision?.categories || [])
        .filter((c) => c !== 'guardrail_unavailable')
        .map(formatGuardrailCategory)
    const failedClosed = !!decision?.failed_closed
        || (decision?.categories || []).includes('guardrail_unavailable')
        || /guardrail check unavailable/i.test(errorMessage || '')
    const stageLabel = decision?.stage ? STAGE_LABELS[decision.stage] || decision.stage : undefined

    let summary: string
    if (failedClosed) {
        summary = 'Blocked because the guardrail check could not run, so the run was stopped to stay safe.'
    } else if (stageLabel && categories.length) {
        summary = `Blocked by guardrails in ${stageLabel}: ${categories.join(', ')}.`
    } else if (stageLabel) {
        summary = `Blocked by guardrails in ${stageLabel}.`
    } else if (categories.length) {
        summary = `Blocked by guardrails: ${categories.join(', ')}.`
    } else {
        summary = 'Blocked by guardrails.'
    }

    return {
        summary,
        stageLabel,
        categories,
        failedClosed,
        policyVersion: decision?.policy_version,
        detail: errorMessage || undefined,
    }
}
