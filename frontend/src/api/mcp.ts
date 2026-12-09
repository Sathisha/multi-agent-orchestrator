import { api, type Schemas } from './typed';
import { executeTool as executeRegistryTool } from './tools';

// Types come from the backend's OpenAPI spec (see ./typed.ts). Secrets in env_vars and
// auth_config come back masked as SECRET_MASK; sending the mask back keeps the stored value.
export const SECRET_MASK = '********';

export type MCPTransport = 'streamable-http' | 'sse' | 'stdio' | 'websocket';
export type MCPAuthType = 'none' | 'bearer' | 'api_key' | 'basic' | 'oauth';

export interface MCPResource {
    uri: string;
    name: string;
    description?: string | null;
    mime_type?: string | null;
}

export interface MCPArgument {
    name: string;
    description?: string;
    required?: boolean;
}

export interface MCPPrompt {
    name: string;
    description?: string | null;
    arguments?: MCPArgument[];
}

/** A server as the API returns it, with resources and prompts given their stored shapes. */
export type MCPServer = Omit<Schemas['MCPServerResponse'], 'resources' | 'prompts'> & {
    resources?: MCPResource[];
    prompts?: MCPPrompt[];
};
export type MCPServerStatus = Schemas['MCPServerStatus'];
export type MCPOAuthStatus = Schemas['MCPOAuthStatus'];
export type MCPOAuthCallback = Schemas['MCPOAuthCallbackRequest'];

/** A tool discovered on an MCP server (stored in the tool registry). */
export interface Tool {
    id: string;
    name: string;
    description: string;
    input_schema: Record<string, any>;
}

export type CreateMCPServerRequest = Schemas['MCPServerRequest'];
export type UpdateMCPServerRequest = Schemas['MCPServerUpdateRequest'];

const asServer = (server: Schemas['MCPServerResponse']): MCPServer => server as MCPServer;

export const mcpApi = {
    listServers: async (): Promise<MCPServer[]> =>
        (await api.get('/api/v1/mcp-servers/')).map(asServer),

    getServer: async (id: string): Promise<MCPServer> =>
        asServer(await api.get('/api/v1/mcp-servers/{server_id}', { path: { server_id: id } })),

    createServer: async (data: CreateMCPServerRequest): Promise<MCPServer> =>
        asServer(await api.post('/api/v1/mcp-servers/', { body: data })),

    /** Partial update: omitted fields keep their value. */
    updateServer: async (id: string, data: UpdateMCPServerRequest): Promise<MCPServer> =>
        asServer(await api.put('/api/v1/mcp-servers/{server_id}', { path: { server_id: id }, body: data })),

    deleteServer: async (id: string): Promise<void> => {
        await api.delete('/api/v1/mcp-servers/{server_id}', { path: { server_id: id } });
    },

    /** Connect and re-discover tools, resources and prompts. */
    introspectServer: async (id: string): Promise<MCPServer> =>
        asServer(await api.post('/api/v1/mcp-servers/{server_id}/introspect', { path: { server_id: id } })),

    /** Start an OAuth authorization: returns the URL to send the browser to. */
    startAuthorization: (id: string): Promise<Schemas['MCPOAuthAuthorizeResponse']> =>
        api.post('/api/v1/mcp-servers/{server_id}/oauth/authorize', { path: { server_id: id } }),

    /** Finish an authorization with the query parameters the authorization server sent back. */
    completeAuthorization: async (callback: MCPOAuthCallback): Promise<MCPServer> =>
        asServer(await api.post('/api/v1/mcp-servers/oauth/callback', { body: callback })),

    /** Forget the server's OAuth tokens and client registration. */
    revokeAuthorization: async (id: string): Promise<MCPServer> =>
        asServer(await api.delete('/api/v1/mcp-servers/{server_id}/oauth', { path: { server_id: id } })),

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

    /** Run a registry tool that belongs to an MCP server, like an agent would. */
    executeTool: (toolId: string, args: Record<string, any>): Promise<unknown> =>
        executeRegistryTool(toolId, args),

    readResource: (serverId: string, uri: string): Promise<any> =>
        api.post('/api/v1/mcp-servers/{server_id}/resources/read', { path: { server_id: serverId }, query: { uri } }),

    getPrompt: (serverId: string, promptName: string, args: Record<string, string> = {}): Promise<any> =>
        api.post('/api/v1/mcp-servers/{server_id}/prompts/{prompt_name}/get', {
            path: { server_id: serverId, prompt_name: promptName },
            body: args,
        }),
};
