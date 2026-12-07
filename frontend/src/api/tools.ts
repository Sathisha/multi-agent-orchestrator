import { api, type Schemas } from './typed'

// Types come from the backend's OpenAPI spec (see ./typed.ts).
// Sandbox settings: docs/CUSTOM_TOOL_SANDBOX.md. Secret values are write-only (set with a
// string, delete with null); responses only carry secret_names.
export type Tool = Schemas['ToolResponse']
export type CreateToolRequest = Schemas['ToolRequest']
export type UpdateToolRequest = Schemas['ToolUpdateRequest']
export type ToolExecutionResponse = Schemas['ToolExecutionResponse']
export type MCPServer = Schemas['MCPServerResponse']

export const getTools = (): Promise<Tool[]> =>
    api.get('/api/v1/tools')

export const getTool = (id: string): Promise<Tool> =>
    api.get('/api/v1/tools/{tool_id}', { path: { tool_id: id } })

export const createTool = (data: CreateToolRequest): Promise<Tool> =>
    api.post('/api/v1/tools', { body: data })

export const updateTool = (id: string, data: UpdateToolRequest): Promise<Tool> =>
    api.put('/api/v1/tools/{tool_id}', { path: { tool_id: id }, body: data })

export const deleteTool = async (id: string): Promise<void> => {
    await api.delete('/api/v1/tools/{tool_id}', { path: { tool_id: id } })
}

export const validateTool = async (id: string): Promise<{ is_valid: boolean; errors: string[] }> =>
    await api.post('/api/v1/tools/{tool_id}/validate', { path: { tool_id: id } }) as { is_valid: boolean; errors: string[] }

export const executeTool = (
    id: string,
    inputs: Record<string, any>,
    context: Record<string, any> = {},
    timeout_override?: number
): Promise<ToolExecutionResponse> =>
    api.post('/api/v1/tools/{tool_id}/execute', {
        path: { tool_id: id },
        body: { inputs, context, timeout_override },
    })

export const getToolTemplates = (): Promise<any[]> =>
    api.get('/api/v1/tools/templates/') as Promise<any[]>

export const getMCPServers = (): Promise<MCPServer[]> =>
    api.get('/api/v1/mcp-servers/')
