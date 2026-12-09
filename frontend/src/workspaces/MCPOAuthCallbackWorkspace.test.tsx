// @vitest-environment jsdom
import React from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

const { post } = vi.hoisted(() => ({ post: vi.fn() }))
vi.mock('../api/typed', () => ({ api: { post } }))

import MCPOAuthCallbackWorkspace from './MCPOAuthCallbackWorkspace'

function renderAt(url: string) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    return render(
        <React.StrictMode>
            <QueryClientProvider client={client}>
                <MemoryRouter initialEntries={[url]}>
                    <Routes>
                        <Route path="/mcp/oauth/callback" element={<MCPOAuthCallbackWorkspace />} />
                        <Route path="/mcp/:id" element={<div>server page</div>} />
                    </Routes>
                </MemoryRouter>
            </QueryClientProvider>
        </React.StrictMode>
    )
}

beforeEach(() => {
    post.mockReset()
})
afterEach(cleanup)

describe('MCPOAuthCallbackWorkspace', () => {
    it('posts the response once and opens the server', async () => {
        post.mockResolvedValue({ id: 's1', name: 'files' })
        renderAt('/mcp/oauth/callback?code=c1&state=st&iss=https%3A%2F%2Fauth.example.com')
        expect(await screen.findByText('server page')).toBeTruthy()
        expect(post).toHaveBeenCalledTimes(1)
        expect(post).toHaveBeenCalledWith('/api/v1/mcp-servers/oauth/callback', {
            body: { state: 'st', code: 'c1', iss: 'https://auth.example.com', error: null, error_description: null },
        })
    })

    it('shows why the authorization failed', async () => {
        post.mockImplementation(() => Promise.reject(Object.assign(new Error('Request failed'), {
            response: { data: { detail: 'The authorization server refused (access_denied)' } },
        })))
        renderAt('/mcp/oauth/callback?error=access_denied&state=st')
        expect(await screen.findByText('The authorization server refused (access_denied)')).toBeTruthy()
        await waitFor(() => expect(post).toHaveBeenCalledTimes(1))
    })

    it('needs a state', () => {
        renderAt('/mcp/oauth/callback')
        expect(screen.getByText(/needs the response/)).toBeTruthy()
        expect(post).not.toHaveBeenCalled()
    })
})
