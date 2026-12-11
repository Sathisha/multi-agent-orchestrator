/**
 * MCP server data through TanStack Query. Every screen that shows MCP servers
 * reads from these keys, so a change on one screen shows up on the others.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { mcpApi, type CreateMCPServerRequest, type MCPOAuthCallback, type MCPServer, type UpdateMCPServerRequest } from '../api/mcp'

export const mcpKeys = {
    all: ['mcp-servers'] as const,
    list: () => [...mcpKeys.all, 'list'] as const,
    detail: (id: string) => [...mcpKeys.all, 'detail', id] as const,
    tools: (id: string) => [...mcpKeys.all, 'tools', id] as const,
}

/** All servers; refreshed every 30 seconds while a screen shows them. */
export function useMCPServers() {
    return useQuery({ queryKey: mcpKeys.list(), queryFn: mcpApi.listServers, refetchInterval: 30_000 })
}

export function useMCPServer(id: string | undefined) {
    return useQuery({
        queryKey: mcpKeys.detail(id ?? ''),
        queryFn: () => mcpApi.getServer(id as string),
        enabled: !!id,
    })
}

export function useMCPServerTools(id: string | undefined, enabled = true) {
    return useQuery({
        queryKey: mcpKeys.tools(id ?? ''),
        queryFn: () => mcpApi.listTools(id as string),
        enabled: !!id && enabled,
    })
}

/** Put a fresh server into the caches and refetch the rest. */
function useStoreServer() {
    const queryClient = useQueryClient()
    return (server: MCPServer) => {
        queryClient.setQueryData(mcpKeys.detail(server.id), server)
        queryClient.invalidateQueries({ queryKey: mcpKeys.list() })
        queryClient.invalidateQueries({ queryKey: mcpKeys.tools(server.id) })
        // The tool registry lists MCP tools too.
        queryClient.invalidateQueries({ queryKey: ['tools'] })
    }
}

export function useCreateMCPServer() {
    const store = useStoreServer()
    return useMutation({
        mutationFn: (data: CreateMCPServerRequest) => mcpApi.createServer(data),
        onSuccess: store,
    })
}

export function useUpdateMCPServer(id: string) {
    const store = useStoreServer()
    return useMutation({
        mutationFn: (data: UpdateMCPServerRequest) => mcpApi.updateServer(id, data),
        onSuccess: store,
    })
}

export function useDeleteMCPServer() {
    const queryClient = useQueryClient()
    return useMutation({
        mutationFn: (id: string) => mcpApi.deleteServer(id),
        onSuccess: (_, id) => {
            queryClient.removeQueries({ queryKey: mcpKeys.detail(id) })
            queryClient.invalidateQueries({ queryKey: mcpKeys.list() })
            queryClient.invalidateQueries({ queryKey: ['tools'] })
        },
    })
}

/** Reconnect and re-discover tools, resources and prompts. */
export function useRefreshMCPServer() {
    const store = useStoreServer()
    const queryClient = useQueryClient()
    return useMutation({
        mutationFn: (id: string) => mcpApi.introspectServer(id),
        onSuccess: store,
        // A failed connection still changes status and last_error.
        onError: (_, id) => {
            queryClient.invalidateQueries({ queryKey: mcpKeys.detail(id) })
            queryClient.invalidateQueries({ queryKey: mcpKeys.list() })
        },
    })
}

/** Where to return after the authorization server sends the browser back. */
export const OAUTH_RETURN_KEY = 'mcp-oauth-return'

/** Start an OAuth authorization and send the browser to the authorization server. */
export function useStartMCPAuthorization() {
    return useMutation({
        mutationFn: (id: string) => mcpApi.startAuthorization(id),
        onSuccess: (response, id) => {
            sessionStorage.setItem(OAUTH_RETURN_KEY, id)
            window.location.assign(response.authorization_url)
        },
    })
}

export function useCompleteMCPAuthorization() {
    const store = useStoreServer()
    return useMutation({
        mutationFn: (callback: MCPOAuthCallback) => mcpApi.completeAuthorization(callback),
        onSuccess: store,
    })
}

export function useRevokeMCPAuthorization() {
    const store = useStoreServer()
    return useMutation({
        mutationFn: (id: string) => mcpApi.revokeAuthorization(id),
        onSuccess: store,
    })
}

/** The API's error message, for showing to the user. */
export function errorMessage(error: unknown, fallback = 'Something went wrong'): string {
    const detail = (error as any)?.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg
    return (error as any)?.message || fallback
}
