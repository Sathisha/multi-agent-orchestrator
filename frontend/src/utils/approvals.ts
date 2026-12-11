/**
 * Helpers for runs that wait for a person to approve a tool call.
 *
 * The backend marks an agent run or a chain execution `awaiting_approval` when an
 * agent calls a tool marked "needs approval", and records the call:
 * - agent runs: `output_data.approval`
 * - chain nodes: `node_results[nodeId].approval` (with `awaiting_approval: true`)
 * - chat messages: `message_metadata.approvals` (with `awaiting_approval: true`)
 */

export interface PendingCall {
    id?: string
    tool_name?: string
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

/** One sentence naming the tools a run waits for. */
export const describePendingCalls = (calls: PendingCall[]): string => {
    const names = Array.from(new Set(calls.map((c) => c.tool_name || 'a tool'))).sort()
    const list = names.length ? names.join(', ') : 'a tool'
    return `Waiting for someone to approve ${list}. The run continues on its own after the decision.`
}

/** Arguments as short readable text for a list row. */
export const formatArguments = (args?: Record<string, unknown> | null, max = 200): string => {
    const text = JSON.stringify(args || {})
    return text.length > max ? `${text.slice(0, max - 1)}…` : text
}
