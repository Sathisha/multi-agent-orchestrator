// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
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
})
