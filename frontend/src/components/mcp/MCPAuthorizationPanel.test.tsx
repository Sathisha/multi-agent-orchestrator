// @vitest-environment jsdom
import React from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const { post, del } = vi.hoisted(() => ({ post: vi.fn(), del: vi.fn() }))
vi.mock('../../api/typed', () => ({ api: { post, delete: del } }))

import MCPAuthorizationPanel from './MCPAuthorizationPanel'
import type { MCPServer } from '../../api/mcp'

const server = (oauth: MCPServer['oauth']): MCPServer => ({
    id: 's1', name: 'files', description: null, base_url: 'https://mcp.example.com/mcp', version: '1',
    status: oauth?.authorized ? 'connected' : 'authorization_required', protocol: 'streamable-http',
    capabilities: [], last_connected_at: null, error_count: 0, auth_config: { type: 'oauth' }, env_vars: {}, oauth,
} as MCPServer)

function renderPanel(s: MCPServer, canManage = true) {
    const client = new QueryClient()
    return render(
        <QueryClientProvider client={client}>
            <MCPAuthorizationPanel server={s} canManage={canManage} />
        </QueryClientProvider>
    )
}

const assign = vi.fn()
beforeEach(() => {
    post.mockReset()
    del.mockReset()
    assign.mockReset()
    Object.defineProperty(window, 'location', { value: { ...window.location, assign }, writable: true })
})
afterEach(cleanup)

describe('MCPAuthorizationPanel', () => {
    it('sends the browser to the authorization server', async () => {
        post.mockResolvedValue({ authorization_url: 'https://auth.example.com/authorize?x=1', expires_at: '2026-12-09T16:00:00Z' })
        renderPanel(server({ authorized: false }))
        fireEvent.click(screen.getByRole('button', { name: 'Authorize' }))
        await waitFor(() => expect(assign).toHaveBeenCalledWith('https://auth.example.com/authorize?x=1'))
        expect(post).toHaveBeenCalledWith('/api/v1/mcp-servers/{server_id}/oauth/authorize', { path: { server_id: 's1' } })
        expect(sessionStorage.getItem('mcp-oauth-return')).toBe('s1')
    })

    it('shows the grant and disconnects', async () => {
        del.mockResolvedValue(server({ authorized: false }))
        renderPanel(server({
            authorized: true, scope: 'files:read', issuer: 'https://auth.example.com', refreshable: true,
            registration: 'dynamic', authorized_at: '2026-12-09T10:00:00Z', expires_at: '2999-01-01T00:00:00Z',
        }))
        expect(screen.getByText('files:read')).toBeTruthy()
        expect(screen.getByText('Dynamic client registration')).toBeTruthy()
        expect(screen.getByText(/renewed automatically/)).toBeTruthy()
        fireEvent.click(screen.getByRole('button', { name: 'Disconnect' }))
        await waitFor(() => expect(del).toHaveBeenCalledWith('/api/v1/mcp-servers/{server_id}/oauth', { path: { server_id: 's1' } }))
    })

    it('has no buttons for viewers', () => {
        renderPanel(server({ authorized: false }), false)
        expect(screen.queryByRole('button', { name: 'Authorize' })).toBeNull()
    })
})
