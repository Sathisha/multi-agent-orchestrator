// @vitest-environment jsdom
import React from 'react'
import { beforeEach, expect, it, vi } from 'vitest'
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

const toolsApi = vi.hoisted(() => ({ getTools: vi.fn() }))
vi.mock('../../api/tools', () => toolsApi)

import AgentCreationWizard from './AgentCreationWizard'

beforeEach(() => {
    toolsApi.getTools.mockReset()
    toolsApi.getTools.mockResolvedValue([
        { id: 't1', name: 'Calculator', description: 'Does sums' },
        { id: 't2', name: 'Internet Search', description: 'Searches the web' },
    ])
})

async function openToolsTab() {
    fireEvent.change(screen.getByLabelText(/Agent Name/), { target: { value: 'My agent' } })
    fireEvent.click(screen.getByRole('tab', { name: 'Configuration' }))
    fireEvent.mouseDown(screen.getByRole('combobox'))
    fireEvent.click(await screen.findByRole('option', { name: 'model-two (anthropic)' }))
    fireEvent.click(screen.getByRole('button', { name: /Next/ }))
}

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

it('gives the agent the registered tools picked in the form', async () => {
    const onCreate = vi.fn()
    renderWithProviders(<AgentCreationWizard open onClose={vi.fn()} onCreate={onCreate} />)

    await openToolsTab()
    fireEvent.click(await screen.findByText('Calculator'))
    fireEvent.click(screen.getByText('Internet Search'))
    fireEvent.click(screen.getByText('Calculator')) // picked, then dropped again
    fireEvent.click(screen.getByRole('button', { name: /Next/ }))
    fireEvent.click(screen.getByRole('button', { name: /Create Agent/ }))

    // Agent runs read available_tools; a `tools` key in the config is ignored.
    expect(onCreate.mock.calls[0][0].available_tools).toEqual(['t2'])
    expect(onCreate.mock.calls[0][0].config).not.toHaveProperty('tools')
})

it('says so when the tools cannot be loaded, and still creates the agent', async () => {
    toolsApi.getTools.mockRejectedValue(new Error('down'))
    const onCreate = vi.fn()
    renderWithProviders(<AgentCreationWizard open onClose={vi.fn()} onCreate={onCreate} />)

    await openToolsTab()
    expect(await screen.findByText(/Could not load the tools/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Next/ }))
    fireEvent.click(screen.getByRole('button', { name: /Create Agent/ }))

    expect(onCreate.mock.calls[0][0].available_tools).toEqual([])
})
