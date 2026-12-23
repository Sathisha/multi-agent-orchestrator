import { api, type Schemas } from './typed'

// Types come from the backend's OpenAPI spec (see ./typed.ts).
export type Agent = Schemas['AgentResponse']
export type AgentStatus = NonNullable<Schemas['AgentUpdateRequest']['status']>
export type AgentType = NonNullable<Schemas['AgentCreateRequest']['type']>
export type CreateAgentRequest = Schemas['AgentCreateRequest']
export type UpdateAgentRequest = Schemas['AgentUpdateRequest']
export type ExecuteAgentRequest = Schemas['ExecuteAgentRequest']
export type ExecuteAgentResponse = Schemas['ExecuteAgentResponse']
export type ExecutionStatusResponse = Schemas['ExecutionStatusResponse']
export type AgentStatistics = Schemas['AgentStatisticsResponse']
export type AgentTemplate = Schemas['AgentTemplate']
export type PromptRefinementRequest = Schemas['PromptRefinementRequest']
export type PromptRefinementResponse = Schemas['PromptRefinementResponse']
export type AgentRoleResponse = Schemas['AgentRoleResponse']
export type AgentRoleAssignRequest = Schemas['AgentRoleAssignRequest']

export const getAgents = (): Promise<Agent[]> =>
    api.get('/api/v1/agents')

export const getAgent = (id: string): Promise<Agent> =>
    api.get('/api/v1/agents/{agent_id}', { path: { agent_id: id } })

export const getAgentStatistics = (id: string): Promise<AgentStatistics> =>
    api.get('/api/v1/agents/{agent_id}/statistics', { path: { agent_id: id } })

export const createAgent = (data: CreateAgentRequest): Promise<Agent> =>
    api.post('/api/v1/agents', { body: data })

export const updateAgent = (id: string, data: UpdateAgentRequest): Promise<Agent> =>
    api.put('/api/v1/agents/{agent_id}', { path: { agent_id: id }, body: data })

export const deleteAgent = async (id: string): Promise<void> => {
    await api.delete('/api/v1/agents/{agent_id}', { path: { agent_id: id } })
}

export type DeletedAgent = Schemas['DeletedAgentResponse']
export type RestoredAgent = Schemas['RestoredAgentResponse']

export const getDeletedAgents = (): Promise<DeletedAgent[]> =>
    api.get('/api/v1/agents/deleted', { query: { limit: 1000 } })

export const restoreAgent = (id: string): Promise<RestoredAgent> =>
    api.post('/api/v1/agents/{agent_id}/restore', { path: { agent_id: id } })

export const executeAgent = (agentId: string, data: ExecuteAgentRequest): Promise<ExecuteAgentResponse> =>
    api.post('/api/v1/agent-executor/{agent_id}/execute', { path: { agent_id: agentId }, body: data })

export const getExecutionStatus = (executionId: string): Promise<ExecutionStatusResponse> =>
    api.get('/api/v1/agent-executor/executions/{execution_id}/status', { path: { execution_id: executionId } })

export const getAgentTemplates = (): Promise<AgentTemplate[]> =>
    api.get('/api/v1/agent-templates/')

export const getAgentRoles = (agentId: string): Promise<AgentRoleResponse[]> =>
    api.get('/api/v1/agents/{agent_id}/roles', { path: { agent_id: agentId } })

export const assignAgentRole = (agentId: string, data: AgentRoleAssignRequest): Promise<AgentRoleResponse> =>
    api.post('/api/v1/agents/{agent_id}/roles', { path: { agent_id: agentId }, body: data })

export const revokeAgentRole = async (agentId: string, roleId: string): Promise<void> => {
    await api.delete('/api/v1/agents/{agent_id}/roles/{role_id}', { path: { agent_id: agentId, role_id: roleId } })
}

export const refinePrompt = (data: PromptRefinementRequest): Promise<PromptRefinementResponse> =>
    api.post('/api/v1/agents/refine-prompt', { body: data })
