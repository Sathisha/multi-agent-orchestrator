import { describe, expect, it } from 'vitest'
import { describePendingCalls, formatArguments, isAwaitingApprovalStatus, pendingCalls } from './approvals'

describe('approval helpers', () => {
    it('recognises the waiting status', () => {
        expect(isAwaitingApprovalStatus('awaiting_approval')).toBe(true)
        expect(isAwaitingApprovalStatus('blocked')).toBe(false)
        expect(isAwaitingApprovalStatus(undefined)).toBe(false)
    })

    it('finds pending calls in agent output, chat metadata and node results', () => {
        const call = { id: 'a1', tool_name: 'delete_file' }
        expect(pendingCalls({ awaiting_approval: true, approval: call })).toEqual([call])
        expect(pendingCalls({ awaiting_approval: true, approvals: [call] })).toEqual([call])
        expect(pendingCalls({
            __states__: { n1: 'AWAITING_APPROVAL' },
            n1: { awaiting_approval: true, approval: call },
            n2: { output: {} },
        })).toEqual([call])
        expect(pendingCalls(null)).toEqual([])
    })

    it('names the tools once each', () => {
        expect(describePendingCalls([{ tool_name: 'b' }, { tool_name: 'a' }, { tool_name: 'b' }]))
            .toMatch(/approve a, b\./)
    })

    it('names workflow steps apart from tools', () => {
        const step = { kind: 'workflow_step' as const, tool_name: 'Sign-off' }
        expect(describePendingCalls([step])).toMatch(/approve the workflow step Sign-off\./)
        expect(describePendingCalls([step, { tool_name: 'a' }])).toMatch(/approve a and the workflow step Sign-off\./)
    })

    it('says what an input step waits for', () => {
        const input = { kind: 'workflow_input' as const, tool_name: 'Brief' }
        expect(describePendingCalls([input])).toMatch(/someone to fill in the workflow step Brief\./)
        expect(describePendingCalls([input, { tool_name: 'a' }])).toMatch(/to approve a and to fill in the workflow step Brief\./)
    })

    it('shortens long arguments', () => {
        expect(formatArguments({ path: 'x'.repeat(500) }, 20)).toHaveLength(20)
    })
})
