/**
 * API client for Chain Orchestration endpoints.
 */

import { api } from './typed'
import {
    Chain,
    ChainListItem,
    ChainCreateRequest,
    ChainUpdateRequest,
    ChainExecuteRequest,
    ChainExecution,
    ChainExecutionListItem,
    ChainExecutionLog,
    ChainValidationResult,
    ChainExecutionStatusResponse,
} from '../types/chain'

// ============================================================================
// Chain CRUD
// ============================================================================

export const listChains = (params?: {
    skip?: number
    limit?: number
    status?: string
    category?: string
}): Promise<ChainListItem[]> =>
    api.get('/api/v1/chains', { query: params })

export const getChain = (chainId: string): Promise<Chain> =>
    api.get('/api/v1/chains/{chain_id}', { path: { chain_id: chainId } })

export const createChain = (request: ChainCreateRequest): Promise<Chain> =>
    api.post('/api/v1/chains', { body: request })

export const updateChain = (chainId: string, request: ChainUpdateRequest): Promise<Chain> =>
    api.put('/api/v1/chains/{chain_id}', { path: { chain_id: chainId }, body: request })

export const deleteChain = async (chainId: string): Promise<void> => {
    await api.delete('/api/v1/chains/{chain_id}', { path: { chain_id: chainId } })
}

// ============================================================================
// Chain Validation
// ============================================================================

export const validateChain = (chainId: string): Promise<ChainValidationResult> =>
    api.post('/api/v1/chains/{chain_id}/validate', { path: { chain_id: chainId } })

// ============================================================================
// Chain Execution
// ============================================================================

export const executeChain = (chainId: string, request: ChainExecuteRequest): Promise<ChainExecution> =>
    api.post('/api/v1/chains/{chain_id}/execute', { path: { chain_id: chainId }, body: request })

export const getChainExecutions = (
    chainId: string,
    params?: { skip?: number; limit?: number }
): Promise<ChainExecutionListItem[]> =>
    api.get('/api/v1/chains/{chain_id}/executions', { path: { chain_id: chainId }, query: params })

// The default ("detailed") view returns the full execution; view=simple returns only outputs.
export const getExecution = (executionId: string): Promise<ChainExecution> =>
    api.get('/api/v1/chains/executions/{execution_id}', { path: { execution_id: executionId } }) as Promise<ChainExecution>

export const getExecutionStatus = (executionId: string): Promise<ChainExecutionStatusResponse> =>
    api.get('/api/v1/chains/executions/{execution_id}/status', { path: { execution_id: executionId } })

export const cancelExecution = async (executionId: string): Promise<void> => {
    await api.post('/api/v1/chains/executions/{execution_id}/cancel', { path: { execution_id: executionId } })
}

export const getExecutionLogs = (
    executionId: string,
    params?: { skip?: number; limit?: number; level?: string }
): Promise<ChainExecutionLog[]> =>
    api.get('/api/v1/chains/executions/{execution_id}/logs', { path: { execution_id: executionId }, query: params })
