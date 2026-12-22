// @vitest-environment jsdom
import React from 'react'
import { expect, it, vi } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { renderWithProviders } from '../../test/render'

vi.mock('../../api/llmModels', () => ({
    getModels: vi.fn().mockResolvedValue([
        { id: 'm1', name: 'model-one', provider: 'openai' },
        { id: 'm2', name: 'model-two', provider: 'anthropic' },
    ]),
}))
vi.mock('../../api/agents', () => ({ refinePrompt: vi.fn() }))
vi.mock('../../api/rag', () => ({ getRAGSources: vi.fn().mockResolvedValue([]) }))

import AgentCreationWizard from './AgentCreationWizard'

it('creates the agent on the model picked in the form', async () => {
    const onCreate = vi.fn()
    renderWithProviders(<AgentCreationWizard open onClose={vi.fn()} onCreate={onCreate} />)

    fireEvent.change(screen.getByLabelText(/Agent Name/), { target: { value: 'My agent' } })
    fireEvent.click(screen.getByRole('tab', { name: 'Configuration' }))
    fireEvent.mouseDown(screen.getByRole('combobox'))
    fireEvent.click(await screen.findByRole('option', { name: 'model-two (anthropic)' }))
    for (let i = 0; i < 4 && !screen.queryByRole('button', { name: /Create Agent/ }); i++) {
        fireEvent.click(screen.getByRole('button', { name: /Next/ }))
    }
    fireEvent.click(screen.getByRole('button', { name: /Create Agent/ }))

    expect(onCreate).toHaveBeenCalledTimes(1)
    expect(onCreate.mock.calls[0][0].config).toMatchObject({
        llm_provider: 'anthropic',
        model: 'model-two',
        model_name: 'model-two',
    })
})
