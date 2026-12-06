import { describe, expect, it } from 'vitest'
import { ACCESS, allows, PERMISSIONS } from './permissions'

const viewer = { isSystemAdmin: false, roles: ['view_user'], permissions: ['agent.view', 'workflow.view'] }
const admin = { isSystemAdmin: true, roles: [], permissions: [] }

describe('allows', () => {
    it('grants only listed permissions', () => {
        expect(allows(viewer, PERMISSIONS.AGENT_VIEW)).toBe(true)
        expect(allows(viewer, PERMISSIONS.AGENT_MANAGE)).toBe(false)
        expect(allows(viewer, ACCESS.monitoring.view)).toBe(false)
    })

    it('grants everything to a system admin', () => {
        expect(allows(admin, PERMISSIONS.SYSTEM_CONFIGURE)).toBe(true)
        expect(allows(admin, 'anything.else')).toBe(true)
    })

    it('denies when access is unknown', () => {
        expect(allows(null, PERMISSIONS.AGENT_VIEW)).toBe(false)
        expect(allows(undefined, PERMISSIONS.AGENT_VIEW)).toBe(false)
    })
})
