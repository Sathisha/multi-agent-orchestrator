/**
 * Permission names and what each page and action needs.
 *
 * Mirrors the backend's policy table in backend/shared/api/__init__.py
 * (`_mount(router, read, write)`) and the per-endpoint @requires_permission
 * overrides. The backend still enforces every check; this only keeps the UI
 * from offering things the user would be refused.
 */

export const PERMISSIONS = {
    AGENT_VIEW: 'agent.view',
    AGENT_EXECUTE: 'agent.execute',
    AGENT_CREATE: 'agent.create',
    AGENT_MANAGE: 'agent.manage',
    WORKFLOW_VIEW: 'workflow.view',
    WORKFLOW_EXECUTE: 'workflow.execute',
    WORKFLOW_CREATE: 'workflow.create',
    WORKFLOW_MANAGE: 'workflow.manage',
    USER_MANAGE: 'user.manage',
    ROLE_MANAGE: 'role.manage',
    SYSTEM_CONFIGURE: 'system.configure',
    TOOL_APPROVE: 'tool.approve',
} as const

export type Permission = typeof PERMISSIONS[keyof typeof PERMISSIONS]

const P = PERMISSIONS

/** What each feature needs: `view` to open the page, the rest for actions. */
export const ACCESS = {
    agents: { view: P.AGENT_VIEW, create: P.AGENT_CREATE, manage: P.AGENT_MANAGE, execute: P.AGENT_EXECUTE },
    workflows: { view: P.WORKFLOW_VIEW, create: P.WORKFLOW_CREATE, manage: P.WORKFLOW_MANAGE, execute: P.WORKFLOW_EXECUTE },
    tools: { view: P.AGENT_VIEW, manage: P.SYSTEM_CONFIGURE, execute: P.AGENT_EXECUTE },
    models: { view: P.AGENT_VIEW, manage: P.SYSTEM_CONFIGURE },
    mcp: { view: P.AGENT_VIEW, manage: P.SYSTEM_CONFIGURE },
    knowledge: { view: P.AGENT_VIEW, manage: P.AGENT_MANAGE },
    chat: { view: P.AGENT_VIEW, execute: P.AGENT_EXECUTE },
    // Vision tests start a job through POST /llm-models/test-vision.
    visionTest: { view: P.SYSTEM_CONFIGURE },
    monitoring: { view: P.SYSTEM_CONFIGURE },
    // Tool calls waiting for a person (/tool-approvals).
    approvals: { view: P.TOOL_APPROVE, decide: P.TOOL_APPROVE },
} as const

/** The current user's access, as GET /auth/me/permissions reports it. */
export interface UserAccess {
    isSystemAdmin: boolean
    roles: string[]
    permissions: string[]
}

/** True when `access` allows `permission`. System admins pass every check. */
export const allows = (access: UserAccess | null | undefined, permission: string): boolean => {
    if (!access) return false
    if (access.isSystemAdmin) return true
    return access.permissions.includes(permission)
}
