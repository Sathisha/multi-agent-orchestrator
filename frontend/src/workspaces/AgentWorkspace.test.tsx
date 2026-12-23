// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { renderWithProviders } from '../test/render'
import { allows, UserAccess } from '../auth/permissions'
import type { Agent } from '../api/agents'

const agentsApi = vi.hoisted(() => ({
    getAgents: vi.fn(),
    getAgentTemplates: vi.fn(),
    createAgent: vi.fn(),
    deleteAgent: vi.fn(),
    updateAgent: vi.fn(),
}))
vi.mock('../api/agents', () => agentsApi)
vi.mock('../api/rag', () => ({ assignSourceToAgent: vi.fn() }))
// The wizard is a large form of its own; this file only checks the list screen.
vi.mock('../components/wizards/AgentCreationWizard', () => ({ default: () => null }))

let access: UserAccess | null = null
vi.mock('../context/AuthContext', () => ({
    useAuth: () => ({
        isAuthenticated: access !== null,
        access,
        hasPermission: (p: string) => allows(access, p),
        hasRole: (r: string) => !!access?.roles.includes(r),
        isSuperAdmin: () => !!access?.isSystemAdmin,
    }),
}))

import AgentWorkspace from './AgentWorkspace'

const agent = (id: string, name: string, status: string, description = '') =>
    ({ id, name, status, description, type: 'conversational' }) as unknown as Agent

beforeEach(() => {
    Object.values(agentsApi).forEach(fn => fn.mockReset())
    agentsApi.getAgentTemplates.mockResolvedValue([])
    agentsApi.getAgents.mockResolvedValue([
        agent('a1', 'Support bot', 'active', 'Answers customer tickets'),
        agent('a2', 'Report writer', 'inactive', 'Weekly summaries'),
        agent('a3', 'Triage', 'active'),
    ])
    access = { isSystemAdmin: false, roles: ['developer'], permissions: ['agent.view', 'agent.create', 'agent.manage'] }
})

describe('AgentWorkspace', () => {
    it('lists the agents with their counts', async () => {
        renderWithProviders(<AgentWorkspace />)

        expect(await screen.findByText('Your Agents (3)')).toBeInTheDocument()
        expect(screen.getByText('Support bot')).toBeInTheDocument()
        expect(screen.getByText('Report writer')).toBeInTheDocument()
        expect(screen.getByText('Triage')).toBeInTheDocument()
    })

    it('filters the list by name or description', async () => {
        renderWithProviders(<AgentWorkspace />)
        await screen.findByText('Your Agents (3)')

        fireEvent.change(screen.getByPlaceholderText('Search agents...'), { target: { value: 'weekly' } })

        expect(screen.getByText('Your Agents (1)')).toBeInTheDocument()
        expect(screen.getByText('Report writer')).toBeInTheDocument()
        expect(screen.queryByText('Support bot')).not.toBeInTheDocument()
    })

    it('offers Create Agent only to users who may create agents', async () => {
        renderWithProviders(<AgentWorkspace />)
        await screen.findByText('Your Agents (3)')
        expect(screen.getByRole('button', { name: 'Create Agent' })).toBeInTheDocument()
    })

    it('hides Create Agent and Start/Stop from a read-only user', async () => {
        access = { isSystemAdmin: false, roles: ['view_user'], permissions: ['agent.view'] }
        renderWithProviders(<AgentWorkspace />)
        await screen.findByText('Your Agents (3)')

        expect(screen.queryByRole('button', { name: 'Create Agent' })).not.toBeInTheDocument()
        expect(screen.queryByRole('button', { name: 'Stop' })).not.toBeInTheDocument()
    })

    it('creates an agent from a template on the template\'s model', async () => {
        agentsApi.getAgentTemplates.mockResolvedValue([{
            id: 'content-generator',
            name: 'Content Generator',
            description: 'Writes content',
            agent_type: 'content_generation',
            default_config: { name: 'Content Generator', model: 'some-model', llm_provider: 'anthropic', system_prompt: 'Write.' },
        }])
        agentsApi.createAgent.mockResolvedValue(agent('a4', 'Content Generator', 'draft'))
        renderWithProviders(<AgentWorkspace />)
        await screen.findByText('Your Agents (3)')

        fireEvent.click(screen.getByRole('button', { name: 'Templates' }))
        fireEvent.click(await screen.findByText('Content Generator'))

        await waitFor(() => expect(agentsApi.createAgent).toHaveBeenCalled())
        // Agent runs read the model from model_name; without it they use the default model.
        expect(agentsApi.createAgent.mock.calls[0][0].config).toMatchObject({
            model_name: 'some-model',
            llm_provider: 'anthropic',
        })
    })

    it('keeps the tools of a duplicated agent', async () => {
        agentsApi.getAgents.mockResolvedValue([
            { ...agent('a1', 'Support bot', 'active'), config: { model_name: 'some-model' }, available_tools: ['t1', 't2'] },
        ])
        agentsApi.createAgent.mockResolvedValue(agent('a4', 'Support bot (Copy)', 'draft'))
        renderWithProviders(<AgentWorkspace />)
        await screen.findByText('Your Agents (1)')

        fireEvent.click(screen.getByTestId('MoreVertIcon'))
        fireEvent.click(await screen.findByText('Duplicate'))

        await waitFor(() => expect(agentsApi.createAgent).toHaveBeenCalled())
        expect(agentsApi.createAgent.mock.calls[0][0]).toMatchObject({
            name: 'Support bot (Copy)',
            available_tools: ['t1', 't2'],
        })
    })

    it('says which workflows keep an agent from being deleted', async () => {
        const detail = 'Agent "Triage" is used by 1 workflow: "Inbox". Remove it from them first.'
        agentsApi.deleteAgent.mockRejectedValue({ response: { status: 409, data: { detail } } })
        vi.spyOn(window, 'confirm').mockReturnValue(true)
        renderWithProviders(<AgentWorkspace />)
        await screen.findByText('Your Agents (3)')

        fireEvent.click(screen.getAllByTestId('MoreVertIcon')[2])
        fireEvent.click(await screen.findByText('Delete'))

        expect(await screen.findByText(detail)).toBeInTheDocument()
        expect(agentsApi.deleteAgent.mock.calls[0][0]).toBe('a3')
    })

    it('shows draft agents, which is what templates and Duplicate create', async () => {
        agentsApi.getAgents.mockResolvedValue([agent('a1', 'Support bot (Copy)', 'draft')])
        renderWithProviders(<AgentWorkspace />)
        expect(await screen.findByText('Your Agents (1)')).toBeInTheDocument()
        expect(screen.getByText('Support bot (Copy)')).toBeInTheDocument()
    })
})
