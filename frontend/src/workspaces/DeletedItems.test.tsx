// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { renderWithProviders } from '../test/render'
import { allows, UserAccess } from '../auth/permissions'

const chainsApi = vi.hoisted(() => ({
    listDeletedChains: vi.fn(),
    getDeletedChain: vi.fn(),
    restoreChain: vi.fn(),
    getChainExecutions: vi.fn(),
    getExecution: vi.fn(),
}))
const agentsApi = vi.hoisted(() => ({ getDeletedAgents: vi.fn(), restoreAgent: vi.fn() }))
vi.mock('../api/chains', () => chainsApi)
vi.mock('../api/agents', () => agentsApi)
vi.mock('../api/guardrails', () => ({ getRunGuardrails: vi.fn().mockResolvedValue([]) }))

let access: UserAccess
vi.mock('../context/AuthContext', () => ({
    useAuth: () => ({
        isAuthenticated: true,
        access,
        hasPermission: (p: string) => allows(access, p),
        hasRole: () => false,
        isSuperAdmin: () => access.isSystemAdmin,
    }),
}))

import DeletedAgentsWorkspace from './DeletedAgentsWorkspace'
import DeletedChainRunsWorkspace from './DeletedChainRunsWorkspace'
import DeletedChainsWorkspace from './DeletedChainsWorkspace'

const holding = (...permissions: string[]): UserAccess => ({ isSystemAdmin: false, roles: [], permissions })
const VIEW = ['workflow.view', 'agent.view']
const deletedAt = '2026-12-20T10:00:00Z'
const report = { id: 'c1', name: 'Weekly report', description: null, execution_count: 2, deleted_at: deletedAt, deleted_agents: [] }
const newsletter = { ...report, id: 'c2', name: 'Newsletter', deleted_agents: [{ id: 'a1', name: 'Writer' }] }

const confirm = vi.spyOn(window, 'confirm')

beforeEach(() => {
    for (const fn of [...Object.values(chainsApi), ...Object.values(agentsApi)]) fn.mockReset()
    confirm.mockReset().mockReturnValue(true)
    access = holding(...VIEW, 'workflow.manage', 'agent.manage')
})

const restoreButton = () => screen.findByRole('button', { name: 'Restore' })

describe('Deleted workflows', () => {
    it('restores a workflow and takes it off the list', async () => {
        chainsApi.listDeletedChains.mockResolvedValueOnce([report]).mockResolvedValue([])
        chainsApi.restoreChain.mockResolvedValue({ id: 'c1', name: 'Weekly report', restored_agents: [] })
        renderWithProviders(<DeletedChainsWorkspace />)

        fireEvent.click(await restoreButton())

        expect(await screen.findByText('Workflow "Weekly report" is restored.')).toBeInTheDocument()
        expect(await screen.findByText('No deleted workflows')).toBeInTheDocument()
        expect(chainsApi.restoreChain).toHaveBeenCalledWith('c1', false)
        expect(confirm).not.toHaveBeenCalled()
    })

    it('asks before it restores deleted agents too, and says what they are called now', async () => {
        chainsApi.listDeletedChains.mockResolvedValue([newsletter])
        chainsApi.restoreChain.mockResolvedValue({
            id: 'c2', name: 'Newsletter',
            restored_agents: [{ id: 'a1', name: 'Writer (restored)', renamed_from: 'Writer' }],
        })
        renderWithProviders(<DeletedChainsWorkspace />)

        confirm.mockReturnValueOnce(false)
        fireEvent.click(await restoreButton())
        expect(confirm.mock.calls[0][0]).toContain('deleted too: "Writer"')
        expect(chainsApi.restoreChain).not.toHaveBeenCalled()

        fireEvent.click(await restoreButton())
        expect(await screen.findByText(/restored with 1 agent\..*called "Writer \(restored\)"/)).toBeInTheDocument()
        expect(chainsApi.restoreChain).toHaveBeenCalledWith('c2', true)
    })

    it('says why a restore was refused', async () => {
        const detail = 'Workflow "Weekly report" uses a deleted agent: "Writer". Restore it too.'
        chainsApi.listDeletedChains.mockResolvedValue([report])
        chainsApi.restoreChain.mockRejectedValue({ response: { status: 409, data: { detail } } })
        renderWithProviders(<DeletedChainsWorkspace />)

        fireEvent.click(await restoreButton())

        expect(await screen.findByText(detail)).toBeInTheDocument()
        await waitFor(() => expect(chainsApi.listDeletedChains).toHaveBeenCalledTimes(2))
    })

    it('offers no restore to someone who can only view', async () => {
        access = holding(...VIEW)
        chainsApi.listDeletedChains.mockResolvedValue([report])
        renderWithProviders(<DeletedChainsWorkspace />)

        expect(await screen.findByRole('button', { name: 'View runs' })).toBeEnabled()
        expect(screen.queryByRole('button', { name: 'Restore' })).not.toBeInTheDocument()
    })

    it('needs the right to manage agents when agents have to come back too', async () => {
        access = holding(...VIEW, 'workflow.manage')
        chainsApi.listDeletedChains.mockResolvedValue([newsletter])
        renderWithProviders(<DeletedChainsWorkspace />)

        expect(await restoreButton()).toBeDisabled()
    })
})

describe('Runs of a deleted workflow', () => {
    const run = { id: 'r1', status: 'completed', created_at: deletedAt, started_at: deletedAt }
    const open = () => renderWithProviders(
        <Routes>
            <Route path="/chains/deleted/:chainId" element={<DeletedChainRunsWorkspace />} />
            <Route path="/chains/:chainId" element={<div>Editor</div>} />
        </Routes>,
        { route: '/chains/deleted/c1' },
    )

    beforeEach(() => {
        chainsApi.getDeletedChain.mockResolvedValue({ ...report, nodes: [{ node_id: 'n1', label: 'Write' }] })
        chainsApi.getChainExecutions.mockResolvedValue([run])
        chainsApi.getExecution.mockResolvedValue({
            ...run, input_data: { topic: 'tea' }, node_results: { n1: { output: 'All about tea' }, __states__: {} },
        })
    })

    it('shows what the steps of a run did, by their names', async () => {
        open()

        fireEvent.click(await screen.findByText('completed'))

        expect(await screen.findByText('Write')).toBeInTheDocument()
        expect(screen.getByText(/"topic": "tea"/)).toBeInTheDocument()
        expect(screen.getByText('All about tea')).toBeInTheDocument()
        expect(chainsApi.getExecution).toHaveBeenCalledWith('r1')
    })

    it('loads older runs on request', async () => {
        chainsApi.getChainExecutions.mockImplementation(async (_id: string, { limit }: { limit: number }) =>
            Array.from({ length: Math.min(limit, 60) }, (_, i) => ({ ...run, id: `r${i}` })))
        open()

        fireEvent.click(await screen.findByRole('button', { name: 'Show older runs' }))

        await waitFor(() => expect(screen.getAllByText('completed')).toHaveLength(60))
        expect(screen.queryByRole('button', { name: 'Show older runs' })).not.toBeInTheDocument()
    })

    it('restores the workflow and opens it', async () => {
        chainsApi.restoreChain.mockResolvedValue({ id: 'c1', name: 'Weekly report', restored_agents: [] })
        open()

        fireEvent.click(await restoreButton())
        fireEvent.click(await screen.findByRole('button', { name: 'Open workflow' }))

        expect(screen.getByText('Editor')).toBeInTheDocument()
        expect(chainsApi.getDeletedChain).toHaveBeenCalledTimes(1)
    })
})

describe('Deleted agents', () => {
    const writer = { id: 'a1', name: 'Writer', description: 'Writes', type: 'conversational', deleted_at: deletedAt }

    it('restores an agent and says so when its name was taken', async () => {
        agentsApi.getDeletedAgents.mockResolvedValueOnce([writer]).mockResolvedValue([])
        agentsApi.restoreAgent.mockResolvedValue({ id: 'a1', name: 'Writer (restored)', renamed_from: 'Writer' })
        renderWithProviders(<DeletedAgentsWorkspace />)

        fireEvent.click(await restoreButton())

        expect(await screen.findByText(
            'Agent "Writer" is restored. Another agent is called "Writer" now, so this one is called "Writer (restored)".',
        )).toBeInTheDocument()
        expect(await screen.findByText('No deleted agents')).toBeInTheDocument()
    })

    it('offers no restore to someone who can only view', async () => {
        access = holding(...VIEW)
        agentsApi.getDeletedAgents.mockResolvedValue([writer])
        renderWithProviders(<DeletedAgentsWorkspace />)

        expect(await screen.findByText('Writer')).toBeInTheDocument()
        expect(screen.queryByRole('button', { name: 'Restore' })).not.toBeInTheDocument()
    })
})
