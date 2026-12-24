// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { renderWithProviders } from '../test/render'

const agentsApi = vi.hoisted(() => ({
    getAgent: vi.fn(),
    updateAgent: vi.fn(),
    executeAgent: vi.fn(),
    getExecutionStatus: vi.fn(),
    getAgentStatistics: vi.fn(),
    refinePrompt: vi.fn(),
    getAgentRoles: vi.fn(),
    assignAgentRole: vi.fn(),
    revokeAgentRole: vi.fn(),
}))
vi.mock('../api/agents', () => agentsApi)
vi.mock('../api/llmModels', () => ({
    getModels: vi.fn().mockResolvedValue([
        { id: 'm1', name: 'model-one', provider: 'openai' },
        { id: 'm2', name: 'model-two', provider: 'anthropic' },
    ]),
    discoverOllamaModels: vi.fn().mockResolvedValue([]),
    getModelRetirements: vi.fn().mockResolvedValue([
        { provider: 'openai', model: 'model-one', shutdown_date: '2027-01-14', is_shut_down: false, replacement: 'new', replacement_configured: true, configured: true, used_by: [{ type: 'agent', id: 'a1', name: 'Support bot', step: null, role: 'model' }] },
    ]),
}))
vi.mock('../api/tools', () => ({
    getTools: vi.fn().mockResolvedValue([
        { id: 't1', name: 'Calculator', description: 'Does sums', tool_type: 'custom' },
        { id: 't2', name: 'Internet Search', description: 'Searches the web', tool_type: 'builtin' },
    ]),
}))
vi.mock('../api/users', () => ({ getRoles: vi.fn().mockResolvedValue([]) }))
vi.mock('../api/rag', () => ({
    getRAGSources: vi.fn().mockResolvedValue([]),
    getAgentSources: vi.fn().mockResolvedValue([]),
    assignSourceToAgent: vi.fn(),
    removeSourceFromAgent: vi.fn(),
}))
vi.mock('@monaco-editor/react', () => ({ default: () => null }))
vi.mock('../components/agents/AgentMemoryPanel', () => ({ default: () => null }))
vi.mock('../hooks/usePermissions', () => ({ usePermissions: () => ({ hasPermission: () => true }) }))
vi.mock('../components/PermissionGuard', () => ({
    default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))

import AgentDetailWorkspace from './AgentDetailWorkspace'

async function openConfiguration(config: Record<string, unknown>, fields: Record<string, unknown> = {}) {
    const agent = { id: 'a1', name: 'Support bot', description: '', type: 'conversational', status: 'active', config, available_tools: [], ...fields }
    agentsApi.getAgent.mockResolvedValue(agent)
    agentsApi.updateAgent.mockResolvedValue(agent)
    renderWithProviders(
        <Routes><Route path="/agents/:agentId" element={<AgentDetailWorkspace />} /></Routes>,
        { route: '/agents/a1' },
    )
    fireEvent.click(await screen.findByRole('tab', { name: 'Configuration' }))
    return screen.getByLabelText('Context Memory Enabled') as HTMLInputElement
}

beforeEach(() => {
    Object.values(agentsApi).forEach(fn => fn.mockReset())
    agentsApi.getAgentStatistics.mockResolvedValue({})
    agentsApi.getAgentRoles.mockResolvedValue([])
})

describe('memory switch', () => {
    // Agent runs read memory_enabled first, then the capabilities switch; on by default.
    it.each([
        [{}, true],
        [{ capabilities: { context_memory_enabled: false } }, false],
        [{ memory_enabled: false }, false],
        [{ memory_enabled: false, capabilities: { context_memory_enabled: true } }, false],
        [{ memory_enabled: true, capabilities: { context_memory_enabled: false } }, true],
    ])('shows what runs of an agent with config %j do', async (config, expected) => {
        expect((await openConfiguration(config)).checked).toBe(expected)
    })

    it('turns memory on for an agent created with it off', async () => {
        fireEvent.click(await openConfiguration({ memory_enabled: false }))
        fireEvent.click(screen.getByRole('button', { name: /Save/ }))

        await waitFor(() => expect(agentsApi.updateAgent).toHaveBeenCalled())
        expect(agentsApi.updateAgent.mock.calls[0][1].config).toMatchObject({
            memory_enabled: true,
            capabilities: { context_memory_enabled: true },
        })
    })
})

describe('saving an agent', () => {
    const fullConfig = {
        model: 'model-one',
        model_name: 'model-one',
        llm_provider: 'openai',
        temperature: 0,
        max_tokens: 500,
        fallback_model: { model_name: 'model-two', llm_provider: 'anthropic' },
        max_total_tokens: 20000,
        max_cost_usd: 0.5,
        success_criteria: 'Answers the question',
        failure_criteria: 'Makes things up',
        output_schema: { type: 'object', properties: { id: { type: 'string' } } },
        memory_enabled: false,
        capabilities: { context_memory_enabled: false, knowledge_base_retrieval: false, internet_search_access: true, code_interpreter: false },
        guardrails_enabled: true, // not on the page
        top_p: 0.9, // not on the page
    }

    /** Presses Save Agent and returns what was sent. */
    const save = async () => {
        fireEvent.click(screen.getByRole('button', { name: 'Save Agent' }))
        await waitFor(() => expect(agentsApi.updateAgent).toHaveBeenCalled())
        return agentsApi.updateAgent.mock.calls[0][1]
    }
    const rename = (name: string) => {
        fireEvent.click(screen.getByRole('tab', { name: 'Overview' }))
        fireEvent.change(screen.getByPlaceholderText('Agent name'), { target: { value: name } })
    }
    const pick = async (index: number, option: string) => {
        fireEvent.mouseDown(screen.getAllByRole('combobox')[index])
        fireEvent.click(await screen.findByRole('option', { name: option }))
    }

    it('keeps every other setting when only the name changes', async () => {
        await openConfiguration(fullConfig, { system_prompt: 'Be kind.', description: 'Helps', available_tools: ['t1'] })
        rename('Help desk')

        const sent = await save()
        expect(sent).toMatchObject({
            name: 'Help desk', description: 'Helps', status: 'active', system_prompt: 'Be kind.', available_tools: ['t1'],
        })
        expect(sent.config).toEqual({ ...fullConfig, available_tools: ['t1'] })
    })

    it('saves the picked model with its provider, where runs read it', async () => {
        await openConfiguration({ ...fullConfig, fallback_model: null })
        await pick(0, 'model-two (anthropic)')

        expect((await save()).config).toMatchObject({
            model: 'model-two', model_name: 'model-two', llm_provider: 'anthropic', fallback_model: null,
        })
    })

    it('warns about a model that is shutting down, on the page and in the model list', async () => {
        await openConfiguration(fullConfig)
        expect(await screen.findByText(/OpenAI shuts down/)).toHaveTextContent('model-one on 14 January 2027')
        fireEvent.mouseDown(screen.getAllByRole('combobox')[0])
        expect(await screen.findByRole('option', { name: 'model-one (openai, shuts down 14 January 2027)' })).toBeInTheDocument()
    })

    it('keeps a model and provider that are no longer in the list', async () => {
        await openConfiguration({ model_name: 'retired-model', llm_provider: 'google' })
        rename('Help desk')
        expect((await save()).config).toMatchObject({ model_name: 'retired-model', llm_provider: 'google' })
    })

    it('saves a picked fallback model, and removes it with None', async () => {
        await openConfiguration({ ...fullConfig, fallback_model: null })
        await pick(1, 'model-two (anthropic)')
        expect((await save()).config.fallback_model).toEqual({ model_name: 'model-two', llm_provider: 'anthropic' })

        await waitFor(() => expect(screen.getByRole('button', { name: 'Save Agent' })).toBeDisabled())
        agentsApi.updateAgent.mockClear()
        await pick(1, 'None')
        expect((await save()).config.fallback_model).toBeNull()
    })

    it('removes budgets when their fields are emptied', async () => {
        await openConfiguration(fullConfig)
        fireEvent.change(screen.getByLabelText('Token Budget per Run'), { target: { value: '' } })
        fireEvent.change(screen.getByLabelText('Cost Budget per Run (USD)'), { target: { value: '' } })
        expect((await save()).config).toMatchObject({ max_total_tokens: null, max_cost_usd: null })
    })

    it('saves tools added and removed in the tool dialog', async () => {
        await openConfiguration(fullConfig, { available_tools: ['t1'] })
        fireEvent.click(screen.getByRole('button', { name: 'Manage Tools' }))
        const dialog = within(await screen.findByRole('dialog'))
        fireEvent.click(dialog.getByText('Internet Search'))
        fireEvent.click(dialog.getByText('Calculator'))
        fireEvent.click(dialog.getByRole('button', { name: 'Done' }))
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

        const sent = await save()
        expect(sent.available_tools).toEqual(['t2'])
        expect(sent.config.available_tools).toEqual(['t2'])
    })

    it('does not save an output schema that is not valid JSON', async () => {
        const alert = vi.fn()
        vi.stubGlobal('alert', alert)
        await openConfiguration({ output_schema: { type: 'object' } })
        fireEvent.click(screen.getByRole('tab', { name: 'Prompt Engineering' }))
        fireEvent.change(screen.getByDisplayValue(/"type": "object"/), { target: { value: '{ "type": ' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save Agent' }))

        expect(alert).toHaveBeenCalledWith(expect.stringContaining('Output schema'))
        expect(agentsApi.updateAgent).not.toHaveBeenCalled()
        vi.unstubAllGlobals()
    })

    it('shows why a save was refused and keeps the edits', async () => {
        await openConfiguration(fullConfig)
        agentsApi.updateAgent.mockRejectedValue({ response: { data: { detail: 'Name already taken' } } })
        rename('Help desk')
        await save()

        expect(await screen.findByText('Failed to update agent: Name already taken')).toBeInTheDocument()
        expect(screen.getByPlaceholderText('Agent name')).toHaveValue('Help desk')
        expect(screen.getByRole('button', { name: 'Save Agent' })).toBeEnabled()
    })
})
