// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'

import { getRunGuardrails, RunGuardrailDecision } from '../../api/guardrails'
import { renderWithProviders } from '../../test/render'
import { describeCheckedItem, guardrailOutcome, summarizeDecisions } from '../../utils/runGuardrails'
import RunGuardrails from './RunGuardrails'

vi.mock('../../api/guardrails', () => ({ getRunGuardrails: vi.fn() }))

const decision = (overrides: Partial<RunGuardrailDecision>): RunGuardrailDecision => ({
    checked_at: '2026-12-22T09:00:00Z', stage: 'input', label: 'user_message', action: 'allow',
    categories: [], failed_closed: false, providers: [], ...overrides,
})

const dropped = decision({
    stage: 'context', label: 'tool_result:search[0]', action: 'block', categories: ['prompt_injection'], node_id: 'n1',
    providers: [{ provider: 'rules', action: 'block', error: false }], duration_ms: 1.6,
})

beforeEach(() => {
    vi.mocked(getRunGuardrails).mockReset()
})

describe('RunGuardrails', () => {
    it('sums up the checks and lists them when opened', async () => {
        vi.mocked(getRunGuardrails).mockResolvedValue([decision({ node_id: 'n1' }), dropped])
        renderWithProviders(<RunGuardrails kind="workflow" executionId="e1" status="completed" nodeLabels={{ n1: 'Research' }} />)

        const summary = await screen.findByRole('button', { name: 'Guardrails: 2 checks, 1 dropped' })
        expect(getRunGuardrails).toHaveBeenCalledWith('workflow', 'e1')
        expect(screen.queryByRole('listitem')).toBeNull()

        fireEvent.click(summary)
        const items = screen.getAllByRole('listitem')
        expect(items[0].textContent).toBe('allowedResearch: User message')
        expect(items[1].textContent).toBe('droppedResearch: Result of search · prompt injectionChecked by rules in 2 ms')
    })

    it('says when nothing was recorded and when loading failed', async () => {
        vi.mocked(getRunGuardrails).mockResolvedValueOnce([])
        renderWithProviders(<RunGuardrails kind="agent" executionId="e1" status="failed" />)
        await screen.findByText('No guardrail checks recorded for this run.')

        vi.mocked(getRunGuardrails).mockRejectedValueOnce(new Error('down'))
        renderWithProviders(<RunGuardrails kind="agent" executionId="e2" status="completed" />)
        await screen.findByText('Guardrail checks could not be loaded.')
    })
})

describe('wording', () => {
    it('tells apart what a block did to the run', () => {
        expect(guardrailOutcome(decision({ action: 'block' }))).toBe('blocked')
        expect(guardrailOutcome(dropped)).toBe('dropped')
        expect(guardrailOutcome({ ...dropped, failed_closed: true })).toBe('check failed')
        expect(guardrailOutcome(decision({ action: 'redact' }))).toBe('redacted')
    })

    it('sums up decisions', () => {
        expect(summarizeDecisions([decision({})])).toBe('1 check, all allowed')
        expect(summarizeDecisions([decision({}), dropped, decision({ action: 'redact' })])).toBe('3 checks, 1 dropped, 1 redacted')
    })

    it('names what was checked', () => {
        expect(['rag_document[1]', 'memory[0]', 'model_response', 'tool_result:list[a]', ''].map(describeCheckedItem))
            .toEqual(['Document 2', 'Memory 1', 'Answer', 'Result of list[a]', 'Content'])
    })
})
