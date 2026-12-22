// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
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
    getModels: vi.fn().mockResolvedValue([]),
    discoverOllamaModels: vi.fn().mockResolvedValue([]),
}))
vi.mock('../api/tools', () => ({ getTools: vi.fn().mockResolvedValue([]) }))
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

async function openConfiguration(config: Record<string, unknown>) {
    const agent = { id: 'a1', name: 'Support bot', description: '', type: 'conversational', status: 'active', config, available_tools: [] }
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
