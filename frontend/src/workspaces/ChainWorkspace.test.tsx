// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { renderWithProviders } from '../test/render'

const chainsApi = vi.hoisted(() => ({
    listChains: vi.fn(),
    createChain: vi.fn(),
    deleteChain: vi.fn(),
    updateChain: vi.fn(),
}))
vi.mock('../api/chains', () => chainsApi)
vi.mock('../components/PermissionGuard', () => ({
    default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))

import ChainWorkspace from './ChainWorkspace'

const chain = { id: 'c1', name: 'Weekly report', status: 'active', node_count: 3, execution_count: 2 }

beforeEach(() => {
    Object.values(chainsApi).forEach(fn => fn.mockReset())
    chainsApi.listChains.mockResolvedValue([chain])
    vi.spyOn(window, 'confirm').mockReturnValue(true)
})

describe('Deleting a workflow', () => {
    it('removes it from the list', async () => {
        chainsApi.deleteChain.mockResolvedValue(undefined)
        renderWithProviders(<ChainWorkspace />)
        await screen.findByText('Weekly report')

        chainsApi.listChains.mockResolvedValue([])
        fireEvent.click(screen.getByTestId('DeleteIcon'))

        await waitFor(() => expect(screen.queryByText('Weekly report')).not.toBeInTheDocument())
        expect(chainsApi.deleteChain).toHaveBeenCalledWith('c1')
    })

    it('says why it was refused', async () => {
        const detail = 'Workflow "Weekly report" has 1 run in progress.'
        chainsApi.deleteChain.mockRejectedValue({ response: { status: 409, data: { detail } } })
        renderWithProviders(<ChainWorkspace />)
        await screen.findByText('Weekly report')

        fireEvent.click(screen.getByTestId('DeleteIcon'))

        expect(await screen.findByText(detail)).toBeInTheDocument()
        expect(screen.getByText('Weekly report')).toBeInTheDocument()
    })
})
