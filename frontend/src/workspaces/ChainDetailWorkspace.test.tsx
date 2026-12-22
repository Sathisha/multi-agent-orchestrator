// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'

import { renderWithProviders } from '../test/render'
import { getChain, updateChain } from '../api/chains'
import ChainDetailWorkspace from './ChainDetailWorkspace'

vi.mock('../api/chains', () => ({
    getChain: vi.fn(),
    updateChain: vi.fn(),
    validateChain: vi.fn(),
    getChainExecutions: vi.fn().mockResolvedValue([]),
    getExecutionStatus: vi.fn(),
}))
vi.mock('../api/agents', () => ({ getAgents: vi.fn().mockResolvedValue([]) }))
vi.mock('../hooks/usePermissions', () => ({ usePermissions: () => ({ hasPermission: () => true }) }))
vi.mock('../components/PermissionGuard', () => ({
    default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))
vi.mock('../components/chain/ChainCanvas', () => ({ default: () => null }))
vi.mock('../components/chain/TestWorkflowModal', () => ({ default: () => null }))
vi.mock('../components/chain/UseAsApiModal', () => ({ default: () => null }))

const chain = (budget: number | null) => ({
    id: 'c1', name: 'Report', description: '', status: 'active', nodes: [], edges: [], max_cost_usd: budget,
})

const open = async (budget: number | null) => {
    vi.mocked(getChain).mockResolvedValue(chain(budget) as any)
    renderWithProviders(
        <Routes><Route path="/chains/:chainId" element={<ChainDetailWorkspace />} /></Routes>,
        { route: '/chains/c1' },
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Info' }))
    return screen.getByLabelText('Cost budget per run (USD)') as HTMLInputElement
}

describe('ChainDetailWorkspace cost budget', () => {
    beforeEach(() => {
        vi.mocked(updateChain).mockReset().mockResolvedValue(chain(null) as any)
    })

    it('shows the budget and saves a new one', async () => {
        const field = await open(0.5)
        expect(field.value).toBe('0.5')
        fireEvent.change(field, { target: { value: '1.25' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save' }))
        await waitFor(() => expect(updateChain).toHaveBeenCalledWith('c1', expect.objectContaining({ max_cost_usd: 1.25 })))
    })

    it('removes the budget when the field is emptied', async () => {
        const field = await open(0.5)
        fireEvent.change(field, { target: { value: '' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save' }))
        await waitFor(() => expect(updateChain).toHaveBeenCalledWith('c1', expect.objectContaining({ max_cost_usd: null })))
    })

    it('does not save an amount the backend refuses', async () => {
        const field = await open(null)
        fireEvent.change(field, { target: { value: '-1' } })
        expect((screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement).disabled).toBe(true)
    })
})
