// @vitest-environment jsdom
import React from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const { get, del } = vi.hoisted(() => ({ get: vi.fn(), del: vi.fn() }))
vi.mock('../../api/typed', () => ({ api: { get, delete: del } }))

import AgentMemoryPanel from './AgentMemoryPanel'

const memory = (id: string, content: string) => ({
    id, agent_id: 'a1', content, memory_type: 'conversation', session_id: 's1',
    importance_score: 0.3, access_count: 0, created_at: '2026-12-09T10:00:00Z', metadata: {},
})

function renderPanel(canManage: boolean) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    return render(
        <QueryClientProvider client={client}>
            <AgentMemoryPanel agentId="a1" canManage={canManage} />
        </QueryClientProvider>
    )
}

beforeEach(() => {
    get.mockReset()
    del.mockReset()
    get.mockResolvedValue({ items: [memory('m1', 'User likes tea'), memory('m2', 'Lives in Paris')], total: 2, limit: 25, offset: 0 })
})
afterEach(cleanup)

describe('AgentMemoryPanel', () => {
    it('lists memories without delete controls for viewers', async () => {
        renderPanel(false)
        expect(await screen.findByText('User likes tea')).toBeTruthy()
        expect(screen.getByText('Lives in Paris')).toBeTruthy()
        expect(screen.getByText('2 memories')).toBeTruthy()
        expect(screen.queryByText('Clear all')).toBeNull()
        expect(screen.queryByRole('button', { name: 'Delete memory' })).toBeNull()
        expect(get).toHaveBeenCalledWith('/api/v1/agents/{agent_id}/memories', {
            path: { agent_id: 'a1' }, query: { limit: 25, offset: 0 },
        })
    })

    it('deletes one memory', async () => {
        del.mockResolvedValue(undefined)
        renderPanel(true)
        await screen.findByText('User likes tea')
        fireEvent.click(screen.getAllByRole('button', { name: 'Delete memory' })[0])
        await waitFor(() => expect(del).toHaveBeenCalledWith(
            '/api/v1/agents/{agent_id}/memories/{memory_id}', { path: { agent_id: 'a1', memory_id: 'm1' } },
        ))
        expect(await screen.findByText('Memory deleted')).toBeTruthy()
    })

    it('clears all memories after confirming', async () => {
        del.mockResolvedValue({ deleted: 2 })
        renderPanel(true)
        await screen.findByText('User likes tea')
        fireEvent.click(screen.getByText('Clear all'))
        expect(del).not.toHaveBeenCalled()
        fireEvent.click(await screen.findByText('Delete all'))
        await waitFor(() => expect(del).toHaveBeenCalledWith('/api/v1/agents/{agent_id}/memories', { path: { agent_id: 'a1' } }))
        expect(await screen.findByText('Deleted 2 memories')).toBeTruthy()
    })

    it('shows the server error when deleting fails', async () => {
        del.mockRejectedValue({ response: { data: { detail: 'The memory vector store is unavailable; nothing was deleted' } } })
        renderPanel(true)
        await screen.findByText('User likes tea')
        fireEvent.click(screen.getAllByRole('button', { name: 'Delete memory' })[1])
        expect(await screen.findByText('The memory vector store is unavailable; nothing was deleted')).toBeTruthy()
    })
})
