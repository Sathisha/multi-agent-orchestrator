/**
 * The MCP server form: values <-> API requests.
 *
 * Secrets come back from the API masked. The form shows them as empty fields
 * marked "saved"; leaving one empty sends the mask back, which keeps the
 * stored value.
 */
import {
    SECRET_MASK,
    type CreateMCPServerRequest,
    type MCPAuthType,
    type MCPServer,
    type MCPTransport,
} from '../api/mcp'

export interface EnvVarRow {
    key: string
    value: string
    /** A value is stored on the server (shown empty). */
    saved?: boolean
}

export type SecretField = 'token' | 'apiKey' | 'password' | 'oauthClientSecret'

export interface MCPServerFormValues {
    name: string
    description: string
    transport: MCPTransport
    /** URL, or the command line for stdio. */
    target: string
    authType: MCPAuthType
    token: string
    apiKey: string
    apiKeyHeader: string
    username: string
    password: string
    oauthClientId: string
    oauthClientSecret: string
    oauthScope: string
    env: EnvVarRow[]
    /** Secret fields with a stored value. */
    saved: SecretField[]
}

export const TRANSPORTS: { value: MCPTransport; label: string; help: string }[] = [
    { value: 'streamable-http', label: 'Streamable HTTP', help: 'The standard MCP transport for remote servers.' },
    { value: 'sse', label: 'HTTP + SSE (legacy)', help: 'For older servers that only speak the 2024 SSE transport.' },
    { value: 'stdio', label: 'Local command (stdio)', help: 'Runs a command on the backend host. Needs MCP_STDIO_ENABLED=true.' },
    { value: 'websocket', label: 'WebSocket (mcp-bridge)', help: 'Only for servers run by the bundled mcp-bridge container.' },
]

export const AUTH_TYPES: { value: MCPAuthType; label: string }[] = [
    { value: 'none', label: 'None' },
    { value: 'oauth', label: 'OAuth (MCP authorization)' },
    { value: 'bearer', label: 'Bearer token' },
    { value: 'api_key', label: 'API key header' },
    { value: 'basic', label: 'Basic (username and password)' },
]

export const isHttpTransport = (t: MCPTransport) => t === 'streamable-http' || t === 'sse'

export const emptyForm = (): MCPServerFormValues => ({
    name: '',
    description: '',
    transport: 'streamable-http',
    target: '',
    authType: 'none',
    token: '',
    apiKey: '',
    apiKeyHeader: 'X-API-Key',
    username: '',
    password: '',
    oauthClientId: '',
    oauthClientSecret: '',
    oauthScope: '',
    env: [],
    saved: [],
})

const TRANSPORT_ALIASES: Record<string, MCPTransport> = {
    '': 'streamable-http', http: 'streamable-http', https: 'streamable-http',
    'streamable-http': 'streamable-http', streamable_http: 'streamable-http',
    sse: 'sse', stdio: 'stdio', websocket: 'websocket', ws: 'websocket', wss: 'websocket',
}

export function formFromServer(server: MCPServer): MCPServerFormValues {
    const auth = (server.auth_config || {}) as Record<string, any>
    const saved: SecretField[] = []
    const secret = (key: string, field: SecretField) => {
        if (auth[key] === undefined) return ''
        if (auth[key] === SECRET_MASK) {
            saved.push(field)
            return ''
        }
        return String(auth[key])
    }
    const authType = (String(auth.type || 'none').toLowerCase() as MCPAuthType)
    return {
        ...emptyForm(),
        name: server.name,
        description: server.description || '',
        transport: TRANSPORT_ALIASES[(server.protocol || '').toLowerCase()] || 'streamable-http',
        target: server.base_url,
        authType: ['none', 'bearer', 'api_key', 'basic', 'oauth'].includes(authType) ? authType : 'none',
        token: secret('token', 'token'),
        apiKey: secret('api_key', 'apiKey'),
        apiKeyHeader: auth.header_name || auth.key_name || 'X-API-Key',
        username: auth.username || '',
        password: secret('password', 'password'),
        oauthClientId: auth.client_id || '',
        oauthClientSecret: secret('client_secret', 'oauthClientSecret'),
        oauthScope: auth.scope || '',
        env: Object.entries(server.env_vars || {}).map(([key, value]) =>
            value === SECRET_MASK ? { key, value: '', saved: true } : { key, value }),
        saved,
    }
}

function secretValue(values: MCPServerFormValues, field: SecretField): string | undefined {
    const typed = values[field]
    if (typed) return typed
    return values.saved.includes(field) ? SECRET_MASK : undefined
}

export function authConfigFromForm(values: MCPServerFormValues): Record<string, string> {
    const config: Record<string, string | undefined> = { type: values.authType }
    switch (values.authType) {
        case 'bearer':
            config.token = secretValue(values, 'token')
            break
        case 'api_key':
            config.api_key = secretValue(values, 'apiKey')
            config.key_name = values.apiKeyHeader.trim() || 'X-API-Key'
            break
        case 'basic':
            config.username = values.username.trim()
            config.password = secretValue(values, 'password')
            break
        case 'oauth':
            config.client_id = values.oauthClientId.trim() || undefined
            config.client_secret = config.client_id ? secretValue(values, 'oauthClientSecret') : undefined
            config.scope = values.oauthScope.trim() || undefined
            break
        default:
            return {}
    }
    return Object.fromEntries(Object.entries(config).filter(([, v]) => v !== undefined && v !== '')) as Record<string, string>
}

export function requestFromForm(values: MCPServerFormValues): CreateMCPServerRequest {
    const env: Record<string, string> = {}
    for (const row of values.env) {
        const key = row.key.trim()
        if (!key) continue
        if (row.value) env[key] = row.value
        else if (row.saved) env[key] = SECRET_MASK
        else env[key] = ''
    }
    return {
        name: values.name.trim(),
        description: values.description.trim() || null,
        base_url: values.target.trim(),
        protocol: values.transport,
        auth_config: values.transport === 'stdio' ? {} : authConfigFromForm(values),
        env_vars: values.transport === 'stdio' ? env : {},
    }
}

/** First problem with the form, or null. */
export function validateForm(values: MCPServerFormValues): string | null {
    if (!values.name.trim()) return 'Give the server a name.'
    const target = values.target.trim()
    if (!target) return values.transport === 'stdio' ? 'Enter the command to run.' : 'Enter the server URL.'
    if (isHttpTransport(values.transport) && !/^https?:\/\//i.test(target)) {
        return 'The URL must start with http:// or https://.'
    }
    if (values.transport === 'websocket' && !/^wss?:\/\//i.test(target)) {
        return 'The URL must start with ws:// or wss://.'
    }
    if (values.authType === 'oauth' && !isHttpTransport(values.transport)) {
        return 'OAuth works with the Streamable HTTP and SSE transports only.'
    }
    if (values.authType === 'oauth' && values.oauthClientSecret && !values.oauthClientId.trim()) {
        return 'A client secret needs a client ID.'
    }
    if (values.authType === 'basic' && !values.username.trim()) return 'Enter the username.'
    return null
}
