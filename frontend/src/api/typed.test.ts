import { describe, expect, it, vi, beforeEach } from 'vitest'

vi.mock('./client', () => ({
    default: { request: vi.fn(async () => ({ data: { ok: true } })) },
}))

import apiClient from './client'
import { api, buildUrl } from './typed'

describe('buildUrl', () => {
    it('strips the /api/v1 prefix the axios client already adds', () => {
        expect(buildUrl('/api/v1/agents')).toBe('/agents')
    })

    it('fills and encodes path parameters', () => {
        expect(buildUrl('/api/v1/agents/{agent_id}/roles/{role_id}', { agent_id: 'a b', role_id: 7 }))
            .toBe('/agents/a%20b/roles/7')
    })

    it('fails loudly on a missing path parameter', () => {
        expect(() => buildUrl('/api/v1/agents/{agent_id}', {})).toThrow(/agent_id/)
    })
})

describe('api', () => {
    beforeEach(() => vi.mocked(apiClient.request).mockClear())

    it('sends method, url, query and body through the shared client', async () => {
        const result = await api.put('/api/v1/tools/{tool_id}', {
            path: { tool_id: 't1' },
            body: { status: 'active' },
        })
        expect(result).toEqual({ ok: true })
        expect(apiClient.request).toHaveBeenCalledWith({
            method: 'put',
            url: '/tools/t1',
            params: undefined,
            data: { status: 'active' },
        })
    })

    it('passes query parameters as params', async () => {
        await api.get('/api/v1/api-keys/', { query: { skip: 0, limit: 10 } })
        expect(apiClient.request).toHaveBeenCalledWith(
            expect.objectContaining({ method: 'get', url: '/api-keys/', params: { skip: 0, limit: 10 } }),
        )
    })
})

// Compile-time checks: `tsc` fails if these stop being errors.
export function typeChecks() {
    // @ts-expect-error unknown path
    void api.get('/api/v1/no-such-route')
    // @ts-expect-error path parameter missing
    void api.get('/api/v1/agents/{agent_id}', { path: {} })
    // @ts-expect-error body field of the wrong type
    void api.post('/api/v1/agents', { body: { name: 42 } })
    // @ts-expect-error GET is not defined for this path
    void api.get('/api/v1/auth/login')
}
