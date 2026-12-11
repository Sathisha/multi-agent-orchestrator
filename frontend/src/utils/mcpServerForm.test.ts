import { describe, expect, it } from 'vitest'
import { SECRET_MASK, type MCPServer } from '../api/mcp'
import { emptyForm, formFromServer, requestFromForm, validateForm } from './mcpServerForm'

const server = (over: Partial<MCPServer>): MCPServer => ({
    id: 's1', name: 'files', description: null, base_url: 'https://mcp.example.com/mcp', version: '1.0.0',
    status: 'connected', protocol: 'streamable-http', capabilities: [], last_connected_at: null, error_count: 0,
    auth_config: {}, env_vars: {}, ...over,
} as MCPServer)

describe('MCP server form', () => {
    it('builds an OAuth request with a pre-registered client', () => {
        const values = {
            ...emptyForm(), name: ' files ', target: 'https://mcp.example.com/mcp', authType: 'oauth' as const,
            oauthClientId: 'abc', oauthClientSecret: 's3cret', oauthScope: 'read write',
        }
        expect(validateForm(values)).toBeNull()
        expect(requestFromForm(values)).toEqual({
            name: 'files', description: null, base_url: 'https://mcp.example.com/mcp', protocol: 'streamable-http',
            auth_config: { type: 'oauth', client_id: 'abc', client_secret: 's3cret', scope: 'read write' },
            env_vars: {},
        })
    })

    it('leaves out a client secret without a client ID, and empty OAuth fields', () => {
        const values = { ...emptyForm(), name: 'x', target: 'https://x.example/mcp', authType: 'oauth' as const }
        expect(requestFromForm(values).auth_config).toEqual({ type: 'oauth' })
    })

    it('sends the mask back for saved secrets left empty, and new values otherwise', () => {
        const values = formFromServer(server({
            auth_config: { type: 'bearer', token: SECRET_MASK },
        }))
        expect(values.token).toBe('')
        expect(values.saved).toEqual(['token'])
        expect(requestFromForm(values).auth_config).toEqual({ type: 'bearer', token: SECRET_MASK })
        expect(requestFromForm({ ...values, token: 'new' }).auth_config).toEqual({ type: 'bearer', token: 'new' })
    })

    it('keeps saved stdio environment variables', () => {
        const values = formFromServer(server({
            protocol: 'stdio', base_url: 'npx server', env_vars: { API_KEY: SECRET_MASK },
        }))
        expect(values.env).toEqual([{ key: 'API_KEY', value: '', saved: true }])
        values.env.push({ key: 'MODE', value: 'fast' })
        expect(requestFromForm(values)).toMatchObject({
            protocol: 'stdio', auth_config: {}, env_vars: { API_KEY: SECRET_MASK, MODE: 'fast' },
        })
    })

    it('reads the old transport aliases', () => {
        expect(formFromServer(server({ protocol: 'http' })).transport).toBe('streamable-http')
        expect(formFromServer(server({ protocol: 'ws', base_url: 'ws://mcp-bridge:8000/mcp/x' })).transport).toBe('websocket')
    })

    it('checks the URL and OAuth transport', () => {
        const base = { ...emptyForm(), name: 'x' }
        expect(validateForm({ ...base, target: 'mcp.example.com' })).toMatch(/http/)
        expect(validateForm({ ...base, transport: 'websocket', target: 'ws://b/x', authType: 'oauth' })).toMatch(/OAuth/)
        expect(validateForm({ ...base, transport: 'stdio', target: '' })).toMatch(/command/)
    })
})
