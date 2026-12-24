
import apiClient from './client'
import { api, type Schemas } from './typed'

// Types come from the backend's OpenAPI spec (see ./typed.ts).
export type RAGSource = Schemas['RAGSourceResponse']
export type CreateWebsiteSourceRequest = Schemas['RAGSourceCreateRequest']

export const getRAGSources = (): Promise<RAGSource[]> =>
    api.get('/api/v1/rag/sources')

export const addWebsiteSource = (data: CreateWebsiteSourceRequest): Promise<RAGSource> =>
    api.post('/api/v1/rag/sources/website', { body: data })

export const uploadPDFSource = async (file: File, name?: string, isPublic = false): Promise<RAGSource> => {
    const formData = new FormData()
    formData.append('file', file)
    if (name) {
        formData.append('name', name)
    }
    formData.append('is_public', String(isPublic))
    const response = await apiClient.post<RAGSource>('/rag/sources/pdf', formData, {
        headers: {
            'Content-Type': 'multipart/form-data'
        }
    })
    return response.data
}

export const deleteRAGSource = async (id: string): Promise<void> => {
    await api.delete('/api/v1/rag/sources/{source_id}', { path: { source_id: id } })
}

export interface QueryResponse {
    content: string
    score: number
    metadata: Record<string, any>
}

// The backend declares no response schema for queries yet.
export const queryRAG = (query: string, limit: number = 5): Promise<QueryResponse[]> =>
    api.post('/api/v1/rag/query', { body: { query, limit } }) as Promise<QueryResponse[]>

// Agent-Source Assignment APIs
export const getAgentSources = (agentId: string): Promise<RAGSource[]> =>
    api.get('/api/v1/rag/agents/{agent_id}/sources', { path: { agent_id: agentId } })

export const assignSourceToAgent = async (agentId: string, sourceId: string): Promise<void> => {
    await api.post('/api/v1/rag/agents/{agent_id}/sources/{source_id}', { path: { agent_id: agentId, source_id: sourceId } })
}

export const removeSourceFromAgent = async (agentId: string, sourceId: string): Promise<void> => {
    await api.delete('/api/v1/rag/agents/{agent_id}/sources/{source_id}', { path: { agent_id: agentId, source_id: sourceId } })
}

// RBAC APIs
export interface SourceRoleResponse {
    role_id: string
    role_name: string
    access_type: 'view' | 'query' | 'modify'
}

export const updateSourceVisibility = (sourceId: string, isPublic: boolean): Promise<RAGSource> =>
    api.patch('/api/v1/rag/sources/{source_id}/visibility', {
        path: { source_id: sourceId },
        query: { is_public: isPublic },
    }) as Promise<RAGSource>

export const getSourceRoles = (sourceId: string): Promise<SourceRoleResponse[]> =>
    api.get('/api/v1/rag/sources/{source_id}/roles', { path: { source_id: sourceId } }) as Promise<SourceRoleResponse[]>

export const assignRoleToSource = async (sourceId: string, roleId: string, accessType: SourceRoleResponse['access_type']): Promise<void> => {
    await api.post('/api/v1/rag/sources/{source_id}/roles/{role_id}', {
        path: { source_id: sourceId, role_id: roleId },
        query: { access_type: accessType },
    })
}

export const removeRoleFromSource = async (sourceId: string, roleId: string): Promise<void> => {
    await api.delete('/api/v1/rag/sources/{source_id}/roles/{role_id}', { path: { source_id: sourceId, role_id: roleId } })
}
