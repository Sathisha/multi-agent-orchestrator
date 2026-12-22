import { api, type Schemas } from './typed'

// Tool calls that wait for a person (tools marked requires_approval).
// See docs/CONFIGURATION.md ("Tool approvals").
export type ToolApproval = Schemas['ToolApprovalResponse']
export type ToolApprovalStatus = ToolApproval['status']

export const listToolApprovals = (
    status?: ToolApprovalStatus,
    limit = 50,
    offset = 0,
): Promise<Schemas['ToolApprovalListResponse']> =>
    api.get('/api/v1/tool-approvals', { query: { ...(status ? { status } : {}), limit, offset } })

/** `values` are the answers to a workflow input step, by field name. */
export const approveToolCall = (id: string, reason?: string, values?: Record<string, unknown>): Promise<ToolApproval> =>
    api.post('/api/v1/tool-approvals/{approval_id}/approve', {
        path: { approval_id: id },
        body: { ...(reason ? { reason } : {}), ...(values ? { values } : {}) },
    })

export const rejectToolCall = (id: string, reason?: string): Promise<ToolApproval> =>
    api.post('/api/v1/tool-approvals/{approval_id}/reject', {
        path: { approval_id: id },
        body: reason ? { reason } : {},
    })
