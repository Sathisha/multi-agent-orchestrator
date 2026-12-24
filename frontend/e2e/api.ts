import { request, type APIRequestContext } from '@playwright/test'
import { ADMIN_EMAIL, ADMIN_PASSWORD, BACKEND_URL, MODEL_NAME } from './settings'

/** The backend API, signed in as the admin. For what a test needs but does not test. */
export async function adminApi(): Promise<APIRequestContext> {
    const anonymous = await request.newContext({ baseURL: BACKEND_URL })
    const login = await anonymous.post('/api/v1/auth/login', { data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD } })
    if (!login.ok()) throw new Error(`Sign-in failed: ${login.status()} ${await login.text()}`)
    const { access_token } = await login.json()
    await anonymous.dispose()
    return request.newContext({ baseURL: BACKEND_URL, extraHTTPHeaders: { Authorization: `Bearer ${access_token}` } })
}

export async function post(api: APIRequestContext, path: string, data: unknown) {
    const response = await api.post(`/api/v1${path}`, { data })
    if (!response.ok()) throw new Error(`POST ${path}: ${response.status()} ${await response.text()}`)
    return response.json()
}

export const createAgent = (api: APIRequestContext, name: string): Promise<{ id: string, name: string }> =>
    post(api, '/agents', {
        name,
        type: 'conversational',
        status: 'active',
        system_prompt: 'You are a test agent.',
        config: { llm_provider: 'ollama', model: MODEL_NAME, model_name: MODEL_NAME },
    })

let counter = 0
/** A name no other test, retry or earlier run on the same database uses. */
export const unique = (name: string) => `${name} ${Date.now().toString(36)}${process.pid}${counter++}`

/** A workflow of three steps: an agent drafts, a person approves, an agent publishes. */
export async function createApprovalWorkflow(api: APIRequestContext) {
    const drafter = await createAgent(api, unique('Drafter'))
    const publisher = await createAgent(api, unique('Publisher'))
    const step = unique('Sign-off')
    const node = (node_id: string, order: number, rest: object) =>
        ({ node_id, position_x: 250, position_y: 50 + order * 200, order_index: order, ...rest })
    const chain: { id: string } = await post(api, '/chains', {
        name: unique('Draft and publish'),
        status: 'active',
        nodes: [
            node('draft', 0, { node_type: 'agent', agent_id: drafter.id, label: 'Draft' }),
            node('approve', 1, { node_type: 'approval', label: step, config: { on_reject: 'stop', instructions: 'Check the draft' } }),
            node('publish', 2, { node_type: 'agent', agent_id: publisher.id, label: 'Publish' }),
        ],
        edges: [
            { edge_id: 'e1', source_node_id: 'draft', target_node_id: 'approve' },
            { edge_id: 'e2', source_node_id: 'approve', target_node_id: 'publish' },
        ],
    })
    return { chainId: chain.id, step }
}
