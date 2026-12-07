/**
 * MCP Bridge Discovery API - Dynamically fetch available MCP servers
 */
import { api } from './typed';

// The backend declares no response schema for these routes yet.
export interface BridgeServer {
    name: string;
    display_name: string;
    command: string;
    requires_env: boolean;
    env_vars: string[];
    websocket_url: string;
}

export interface BridgeDiscoveryResponse {
    bridge_url: string;
    available: boolean;
    servers: BridgeServer[];
}

export const mcpBridgeApi = {
    /** Discover all available MCP servers from the bridge */
    discoverServers: (): Promise<BridgeDiscoveryResponse> =>
        api.get('/api/v1/mcp-bridge/discover') as Promise<BridgeDiscoveryResponse>,

    /** Check if the bridge is healthy and running */
    checkHealth: (): Promise<{ status: string; bridge_url: string }> =>
        api.get('/api/v1/mcp-bridge/health') as Promise<{ status: string; bridge_url: string }>,
};
