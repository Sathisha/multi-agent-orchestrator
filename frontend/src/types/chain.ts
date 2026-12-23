/**
 * TypeScript types for Chain Orchestration.
 */

import type { Schemas } from '../api/typed'

export enum ChainNodeType {
    AGENT = 'agent',
    CONDITION = 'condition',
    AGGREGATOR = 'aggregator',
    PARALLEL_SPLIT = 'parallel_split',
    PARALLEL_JOIN = 'parallel_join',
    START = 'start',
    END = 'end',
    APPROVAL = 'approval',
    INPUT = 'input',
}

export enum ChainStatus {
    DRAFT = 'draft',
    ACTIVE = 'active',
    ARCHIVED = 'archived',
}

export enum ChainExecutionStatus {
    PENDING = 'pending',
    RUNNING = 'running',
    COMPLETED = 'completed',
    FAILED = 'failed',
    CANCELLED = 'cancelled',
    PAUSED = 'paused',
    BLOCKED = 'blocked', // stopped by guardrails at an agent node
    AWAITING_APPROVAL = 'awaiting_approval', // a tool call or an approval step waits for a person
}

// ============================================================================
// Node & Edge Types for React Flow
// ============================================================================

export interface ChainNodeData {
    label: string
    agentId?: string
    agentName?: string
    nodeType: ChainNodeType
    config?: Record<string, any>
}

export interface ChainNode {
    id: string  // node_id
    type: string  // 'agentNode' | 'conditionNode' | etc. (React Flow node type)
    data: ChainNodeData
    position: { x: number; y: number }
}

export interface ChainEdge {
    id: string  // edge_id
    source: string  // source node_id
    target: string  // target node_id
    label?: string
    condition?: Record<string, any>
    type?: string  // Edge type for React Flow
}

// ============================================================================
// API Types: generated from the backend's OpenAPI spec (see api/typed.ts)
// ============================================================================

export type ChainNodeSchema = Schemas['ChainNodeSchema']
export type ChainEdgeSchema = Schemas['ChainEdgeSchema']
export type ChainNodeResponse = Schemas['ChainNodeResponse']
export type ChainEdgeResponse = Schemas['ChainEdgeResponse']
export type Chain = Schemas['ChainResponse']
export type ChainListItem = Schemas['ChainListResponse']
export type ChainCreateRequest = Schemas['ChainCreateRequest']
export type ChainUpdateRequest = Schemas['ChainUpdateRequest']
export type ChainExecuteRequest = Schemas['ChainExecuteRequest']
export type ChainExecution = Schemas['ChainExecutionResponse']
export type ChainExecutionListItem = Schemas['ChainExecutionListResponse']
export type ChainExecutionLog = Schemas['ChainExecutionLogResponse']
export type ChainValidationResult = Schemas['ChainValidationResult']
export type ChainExecutionStatusResponse = Schemas['ChainExecutionStatusResponse']

// ============================================================================
// Utility Functions
// ============================================================================

/**
 * Convert backend ChainNodeResponse to React Flow node format.
 */
export function toReactFlowNode(node: ChainNodeResponse): ChainNode {
    return {
        id: node.node_id,
        type: getNodeTypeForReactFlow(node.node_type as ChainNodeType),
        data: {
            label: node.label,
            agentId: node.agent_id,
            nodeType: node.node_type as ChainNodeType,
            config: node.config || {},
        },
        position: {
            x: node.position_x,
            y: node.position_y,
        },
    }
}

/**
 * Convert backend ChainEdgeResponse to React Flow edge format.
 */
export function toReactFlowEdge(edge: ChainEdgeResponse): ChainEdge {
    return {
        id: edge.edge_id,
        source: edge.source_node_id,
        target: edge.target_node_id,
        label: edge.label,
        condition: edge.condition,
        type: 'smoothstep',  // or 'default', 'step', 'straight'
    }
}

/**
 * Convert React Flow node to backend ChainNodeSchema.
 */
export function toChainNodeSchema(node: ChainNode, index: number): ChainNodeSchema {
    return {
        node_id: node.id,
        node_type: node.data.nodeType,
        agent_id: node.data.agentId,
        label: node.data.label,
        position_x: node.position.x,
        position_y: node.position.y,
        config: node.data.config || {},
        order_index: index,
    }
}

/**
 * Convert React Flow edge to backend ChainEdgeSchema.
 */
export function toChainEdgeSchema(edge: ChainEdge): ChainEdgeSchema {
    return {
        edge_id: edge.id,
        source_node_id: edge.source,
        target_node_id: edge.target,
        condition: edge.condition,
        label: edge.label,
    }
}

/**
 * Get React Flow node type based on chain node type.
 */
function getNodeTypeForReactFlow(nodeType: ChainNodeType): string {
    switch (nodeType) {
        case ChainNodeType.AGENT:
        case ChainNodeType.APPROVAL:
        case ChainNodeType.INPUT:
            return 'agentNode'
        case ChainNodeType.CONDITION:
            return 'conditionNode'
        case ChainNodeType.AGGREGATOR:
            return 'aggregatorNode'
        case ChainNodeType.PARALLEL_SPLIT:
            return 'parallelSplitNode'
        case ChainNodeType.PARALLEL_JOIN:
            return 'parallelJoinNode'
        case ChainNodeType.START:
            return 'startNode'
        case ChainNodeType.END:
            return 'endNode'
        default:
            return 'default'
    }
}

// Type aliases for consistency
export type ChainNodeRequest = ChainNodeSchema
export type ChainEdgeRequest = ChainEdgeSchema
