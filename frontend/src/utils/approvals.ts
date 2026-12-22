/**
 * Helpers for runs that wait for a person to approve a tool call or a workflow step.
 *
 * The backend marks an agent run or a chain execution `awaiting_approval` when an
 * agent calls a tool marked "needs approval" or a workflow reaches an approval step, and records it:
 * - agent runs: `output_data.approval`
 * - chain nodes: `node_results[nodeId].approval` (with `awaiting_approval: true`)
 * - chat messages: `message_metadata.approvals` (with `awaiting_approval: true`)
 */

export interface PendingCall {
    id?: string
    /** `workflow_step` for an approval step; tool_name is then the step's label. */
    kind?: 'tool_call' | 'workflow_step'
    tool_name?: string
    instructions?: string | null
    arguments?: Record<string, unknown>
    status?: string
    expires_at?: string | null
}

export const isAwaitingApprovalStatus = (status?: string | null): boolean =>
    (status || '').toLowerCase() === 'awaiting_approval'

/** True when a chain node result or chat message metadata says it waits for approval. */
export const isAwaitingApprovalRecord = (source: unknown): boolean =>
    !!source && typeof source === 'object' && (source as Record<string, unknown>).awaiting_approval === true

/** The calls a node result, agent output, chat message metadata or node_results map waits for. */
export const pendingCalls = (source: unknown): PendingCall[] => {
    if (!source || typeof source !== 'object') return []
    const record = source as Record<string, unknown>
    if (Array.isArray(record.approvals)) return record.approvals as PendingCall[]
    if (record.approval && typeof record.approval === 'object') return [record.approval as PendingCall]
    // A chain's node_results: collect from every waiting node.
    return Object.entries(record)
        .filter(([key, value]) => !key.startsWith('__') && isAwaitingApprovalRecord(value))
        .flatMap(([, value]) => pendingCalls(value))
}

export const isWorkflowStep = (item: { kind?: string | null }): boolean => item.kind === 'workflow_step'

/** One sentence naming the tools and steps a run waits for. */
export const describePendingCalls = (calls: PendingCall[]): string => {
    const names = (items: PendingCall[], fallback: string) =>
        Array.from(new Set(items.map((c) => c.tool_name || fallback))).sort().join(', ')
    const steps = names(calls.filter(isWorkflowStep), 'a step')
    const tools = names(calls.filter((c) => !isWorkflowStep(c)), 'a tool')
    const list = [
        ...(tools || !steps ? [tools || 'a tool'] : []),
        ...(steps ? [`the workflow step ${steps}`] : []),
    ].join(' and ')
    return `Waiting for someone to approve ${list}. The run continues on its own after the decision.`
}

/** Arguments as short readable text for a list row. */
export const formatArguments = (args?: Record<string, unknown> | null, max = 200): string => {
    const text = JSON.stringify(args || {})
    return text.length > max ? `${text.slice(0, max - 1)}…` : text
}
