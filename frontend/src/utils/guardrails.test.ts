import { describe, expect, it } from 'vitest'
import { describeBlockedRun, formatGuardrailCategory, isBlockedRecord, isBlockedStatus } from './guardrails'

describe('guardrails helpers', () => {
    it('recognises the blocked status in any case', () => {
        expect(isBlockedStatus('blocked')).toBe(true)
        expect(isBlockedStatus('BLOCKED')).toBe(true)
        expect(isBlockedStatus('failed')).toBe(false)
        expect(isBlockedStatus(undefined)).toBe(false)
    })

    it('recognises blocked node results and chat metadata', () => {
        expect(isBlockedRecord({ blocked: true })).toBe(true)
        expect(isBlockedRecord({ blocked: false })).toBe(false)
        expect(isBlockedRecord(null)).toBe(false)
        expect(isBlockedRecord('blocked')).toBe(false)
    })

    it('formats category ids', () => {
        expect(formatGuardrailCategory('prompt_injection')).toBe('prompt injection')
        expect(formatGuardrailCategory('pii:email')).toBe('personal data (email)')
    })

    it('describes a block with stage and categories from agent output_data', () => {
        const info = describeBlockedRun(
            { blocked: true, guardrails: { stage: 'input', categories: ['prompt_injection'], policy_version: '2026-12' } },
            'Blocked by guardrails at input: prompt_injection',
        )
        expect(info.summary).toBe('Blocked by guardrails in the input message: prompt injection.')
        expect(info.categories).toEqual(['prompt injection'])
        expect(info.failedClosed).toBe(false)
        expect(info.policyVersion).toBe('2026-12')
        expect(info.detail).toContain('prompt_injection')
    })

    it('explains a fail-closed block', () => {
        const info = describeBlockedRun(
            { guardrails: { stage: 'output', categories: ['guardrail_unavailable'], failed_closed: true } },
        )
        expect(info.failedClosed).toBe(true)
        expect(info.categories).toEqual([])
        expect(info.summary).toMatch(/could not run/)
    })

    it('falls back to the error message when there is no decision', () => {
        const info = describeBlockedRun(undefined, 'Agent node n1 blocked by guardrails: guardrail check unavailable (x)')
        expect(info.failedClosed).toBe(true)
        const plain = describeBlockedRun(undefined, 'Agent node n1 blocked by guardrails')
        expect(plain.summary).toBe('Blocked by guardrails.')
        expect(plain.detail).toBe('Agent node n1 blocked by guardrails')
    })
})
