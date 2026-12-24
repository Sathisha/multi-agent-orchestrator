// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import { renderWithProviders } from '../test/render'

const getModelRetirements = vi.hoisted(() => vi.fn())
vi.mock('../api/llmModels', () => ({ getModelRetirements }))

import ModelRetirementAlert from './ModelRetirementAlert'

const gpt4o = {
    provider: 'openai', model: 'gpt-4o', shutdown_date: '2027-01-14', is_shut_down: false,
    replacement: 'gpt-6-luna', replacement_configured: false, configured: true,
    used_by: [
        { type: 'agent', id: 'a1', name: 'Support bot', step: null, role: 'model' },
        { type: 'agent', id: 'a2', name: 'Writer', step: null, role: 'fallback' },
        { type: 'workflow', id: 'c1', name: 'Onboarding', step: 'Draft', role: 'model' },
    ],
}

beforeEach(() => {
    getModelRetirements.mockReset()
    getModelRetirements.mockResolvedValue([gpt4o])
})

describe('ModelRetirementAlert', () => {
    it('names the date, the replacement and everything to change', async () => {
        renderWithProviders(<ModelRetirementAlert />)

        const alert = await screen.findByRole('alert')
        expect(alert).toHaveTextContent('OpenAI shuts down gpt-4o on 14 January 2027. Runs that use it will fail from then on.')
        expect(alert).toHaveTextContent('OpenAI recommends gpt-6-luna instead, which has to be added on the LLM Models page first.')
        expect(screen.getByRole('link', { name: 'Support bot' })).toHaveAttribute('href', '/agents/a1')
        expect(screen.getByRole('link', { name: 'Writer (as fallback)' })).toHaveAttribute('href', '/agents/a2')
        expect(screen.getByRole('link', { name: 'Onboarding (step "Draft")' })).toHaveAttribute('href', '/chains/c1')
    })

    it('lists only agents on the agents page', async () => {
        renderWithProviders(<ModelRetirementAlert usedBy="agent" />)

        expect(await screen.findByRole('link', { name: 'Support bot' })).toBeInTheDocument()
        expect(screen.queryByRole('link', { name: /Onboarding/ })).not.toBeInTheDocument()
    })

    it('says that runs fail once the model is gone', async () => {
        getModelRetirements.mockResolvedValue([{ ...gpt4o, is_shut_down: true, replacement_configured: true }])
        renderWithProviders(<ModelRetirementAlert usedBy="agent" id="a1" />)

        const alert = await screen.findByRole('alert')
        expect(alert).toHaveTextContent('OpenAI shut down gpt-4o on 14 January 2027. Runs that use it fail. OpenAI recommends gpt-6-luna instead.')
        expect(screen.queryByRole('link')).not.toBeInTheDocument()
    })

    it('shows nothing on the page of an agent that is fine, or when the check fails', async () => {
        const { unmount } = renderWithProviders(<ModelRetirementAlert usedBy="agent" id="a9" />)
        await waitFor(() => expect(getModelRetirements).toHaveBeenCalled())
        expect(screen.queryByRole('alert')).not.toBeInTheDocument()
        unmount()

        getModelRetirements.mockRejectedValue(new Error('down'))
        renderWithProviders(<ModelRetirementAlert />)
        await waitFor(() => expect(getModelRetirements).toHaveBeenCalledTimes(2))
        expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })
})
