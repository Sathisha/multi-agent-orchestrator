import { api, type Schemas } from './typed';
import { executeTool as executeRegistryTool } from './tools';

// Types come from the backend's OpenAPI spec (see ./typed.ts). Secrets in env_vars and
// auth_config come back masked.
export type MCPProtocol = 'stdio' | 'websocket' | 'http' | 'sse' | 'streamable-http';

export interface MCPResource {
    uri: string;
    name: string;
    description?: string;
    mimeType?: string;
}

export interface MCPArgument {
    name: string;
    description?: string;
    required?: boolean;
}

export interface MCPPrompt {
    name: string;
    description?: string;
    arguments?: MCPArgument[];
}

/** A server as the API returns it, with resources and prompts given their MCP shapes. */
export type MCPServer = Omit<Schemas['MCPServerResponse'], 'resources' | 'prompts'> & {
    resources?: MCPResource[];
    prompts?: MCPPrompt[];
};

/** A tool discovered on an MCP server (stored in the tool registry). */
export interface Tool {
    id: string;
    name: string;
    description: string;
    input_schema: Record<string, any>;
}

export type CreateMCPServerRequest = Schemas['MCPServerRequest'];
export type UpdateMCPServerRequest = Partial<Schemas['MCPServerRequest']>;

const asServer = (server: Schemas['MCPServerResponse']): MCPServer => server as MCPServer;

export const mcpApi = {
    listServers: async (): Promise<MCPServer[]> =>
        (await api.get('/api/v1/mcp-servers/')).map(asServer),

    getServer: async (id: string): Promise<MCPServer> =>
        asServer(await api.get('/api/v1/mcp-servers/{server_id}', { path: { server_id: id } })),

    createServer: async (data: CreateMCPServerRequest): Promise<MCPServer> =>
        asServer(await api.post('/api/v1/mcp-servers/', { body: data })),

    // The backend takes the full server config on update.
    updateServer: async (id: string, data: CreateMCPServerRequest): Promise<MCPServer> =>
        asServer(await api.put('/api/v1/mcp-servers/{server_id}', { path: { server_id: id }, body: data })),

    deleteServer: async (id: string): Promise<void> => {
        await api.delete('/api/v1/mcp-servers/{server_id}', { path: { server_id: id } });
    },

    // Connect and introspect (discovers tools, resources and prompts).
    connectServer: (id: string): Promise<unknown> =>
        api.post('/api/v1/mcp-servers/{server_id}/connect', { path: { server_id: id } }),

    introspectServer: async (id: string): Promise<MCPServer> =>
        asServer(await api.post('/api/v1/mcp-servers/{server_id}/introspect', { path: { server_id: id } })),

    /** The server's tools as stored in the tool registry (no call to the server). */
    listTools: async (serverId: string): Promise<Tool[]> => {
        const tools = await api.get('/api/v1/tools', { query: { mcp_server_id: serverId, status: 'active' } });
        return tools.map(t => ({
            id: t.id,
            name: t.mcp_tool_name || t.name,
            description: t.description || '',
            input_schema: t.input_schema,
        }));
    },

    /** Re-discover the server's tools, then list them. Needs system.configure. */
    refreshTools: async (serverId: string): Promise<{ tools: Tool[] }> => {
        await api.post('/api/v1/mcp-servers/{server_id}/introspect', { path: { server_id: serverId } });
        return { tools: await mcpApi.listTools(serverId) };
    },

    /** Run one of the server's tools through the tool registry, like an agent would. */
    executeTool: async (serverId: string, toolName: string, args: Record<string, any>): Promise<unknown> => {
        const tool = (await mcpApi.listTools(serverId)).find(t => t.name === toolName);
        if (!tool) {
            throw new Error(`Tool "${toolName}" is not registered for this server; refresh the server first`);
        }
        return executeRegistryTool(tool.id, args);
    },

    readResource: (serverId: string, uri: string): Promise<any> =>
        api.post('/api/v1/mcp-servers/{server_id}/resources/read', { path: { server_id: serverId }, query: { uri } }),

    getPrompt: (serverId: string, promptName: string, args: Record<string, string> = {}): Promise<any> =>
        api.post('/api/v1/mcp-servers/{server_id}/prompts/{prompt_name}/get', {
            path: { server_id: serverId, prompt_name: promptName },
            body: args,
        }),
};
