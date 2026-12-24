import React, { useState, useCallback, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Node, Edge } from 'reactflow'
import {
    Box,
    Typography,
    IconButton,
    Button,
    Paper,
    TextField,
    CircularProgress,
    Alert,
    Chip,
    Dialog,
    DialogTitle,
    DialogContent,
    DialogActions,
    List,
    ListItemText,
    ListItemButton,
} from '@mui/material'
import {
    ArrowBack as ArrowBackIcon,
    Save as SaveIcon,
    PlayArrow as PlayArrowIcon,
    Code as CodeIcon,
    History as HistoryIcon,
} from '@mui/icons-material'
import { getChain, updateChain, validateChain, getChainExecutions, getExecutionStatus, cancelExecution } from '../api/chains'
import { Agent, getAgents } from '../api/agents'
import { Chain, ChainNodeRequest, ChainEdgeRequest, ChainExecutionListItem, ChainExecutionStatusResponse } from '../types/chain'
import ChainCanvas from '../components/chain/ChainCanvas'
import EdgeConditionDialog from '../components/chain/EdgeConditionDialog'
import ExecutionHistory from '../components/chain/ExecutionHistory'
import NodeConfigPanel from '../components/chain/NodeConfigPanel'

import TestWorkflowModal from '../components/chain/TestWorkflowModal'
import BlockedRunNotice from '../components/guardrails/BlockedRunNotice'
import RunGuardrails from '../components/guardrails/RunGuardrails'
import AwaitingApprovalNotice from '../components/approvals/AwaitingApprovalNotice'
import { NodeRunStatus } from '../components/chain/AgentNode'
import UseAsApiModal from '../components/chain/UseAsApiModal'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'
import { usePermissions } from '../hooks/usePermissions'

const ChainDetailWorkspace: React.FC = () => {
    const { chainId } = useParams<{ chainId: string }>()
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const { hasPermission } = usePermissions()
    const canManage = hasPermission(ACCESS.workflows.manage)

    const [editMode, setEditMode] = useState(false)
    const [editedName, setEditedName] = useState('')
    const [editedDescription, setEditedDescription] = useState('')
    const [editedBudget, setEditedBudget] = useState('')
    const budgetInvalid = editedBudget !== '' && !(Number(editedBudget) >= 0 && Number(editedBudget) <= 10000)
    const [validationResult, setValidationResult] = useState<any>(null)
    const [addNodeDialogOpen, setAddNodeDialogOpen] = useState(false)

    // Edge configuration state
    const [selectedEdge, setSelectedEdge] = useState<Edge | null>(null)
    const [edgeConfigDialogOpen, setEdgeConfigDialogOpen] = useState(false)

    // Node configuration state
    const [selectedNode, setSelectedNode] = useState<Node | null>(null)
    const [nodeConfigPanelOpen, setNodeConfigPanelOpen] = useState(false)

    // Test Modal state
    const [isTestModalOpen, setIsTestModalOpen] = useState(false)
    const [isUseApiModalOpen, setIsUseApiModalOpen] = useState(false)

    // Execution state
    const [showExecutionPanel, setShowExecutionPanel] = useState(false)
    const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(null)

    // Canvas state
    const [nodes, setNodes] = useState<Node[]>([])
    const [edges, setEdges] = useState<Edge[]>([])

    // Fetch chain
    const { data: chain, isLoading, error } = useQuery<Chain>({
        queryKey: ['chain', chainId],
        queryFn: () => getChain(chainId!),
        enabled: !!chainId,
    })

    // Sync local state when the query data changes (v5 removed query onSuccess)
    useEffect(() => {
        if (!chain) return
        const data = chain
        setEditedName(data.name)
        setEditedDescription(data.description || '')
        setEditedBudget(data.max_cost_usd ? String(data.max_cost_usd) : '')

        // Convert chain nodes to React Flow nodes
        const flowNodes: Node[] = data.nodes.map((node) => ({
            id: node.node_id,
            type: 'agentNode',
            position: { x: node.position_x, y: node.position_y },
            data: {
                label: node.label,
                agentId: node.agent_id,
                nodeType: node.node_type,
                // Saving the canvas sends these back, so they have to be loaded
                config: node.config || {},
            },
        }))
        setNodes(flowNodes)

        // Convert chain edges to React Flow edges
        const flowEdges: Edge[] = data.edges.map((edge) => ({
            id: edge.edge_id,
            source: edge.source_node_id,
            target: edge.target_node_id,
            label: edge.label,
            data: { condition: edge.condition || {} },
            animated: true,
            style: edge.condition && Object.keys(edge.condition || {}).length > 0
                ? { stroke: '#ff9800', strokeDasharray: '5,5', strokeWidth: 2 }
                : { stroke: '#007acc', strokeWidth: 2 },
        }))
        setEdges(flowEdges)
    }, [chain])

    // Fetch agents for the add node dialog
    const { data: agents = [] } = useQuery<Agent[]>({ queryKey: ['agents'], queryFn: getAgents })

    // Fetch executions
    const { data: executions = [], refetch: refetchExecutions, isLoading: isLoadingExecutions } = useQuery<ChainExecutionListItem[]>({
        queryKey: ['chainExecutions', chainId],
        queryFn: () => getChainExecutions(chainId!),
        enabled: !!chainId,
    })

    // Poll execution status if selected and running
    const { data: executionStatus } = useQuery<ChainExecutionStatusResponse>({
        queryKey: ['executionStatus', selectedExecutionId],
        queryFn: () => getExecutionStatus(selectedExecutionId!),
        enabled: !!selectedExecutionId,
        refetchInterval: (query) => {
            const s = query.state.data?.status
            if (s === 'running' || s === 'pending') return 1000
            // Paused for an approval: check now and then for the decision.
            return s === 'awaiting_approval' ? 5000 : false
        },
    })

    // Sync node statuses when the execution status changes (v5 removed query onSuccess).
    // nodes.length is a dependency so statuses apply once the chain graph has loaded.
    useEffect(() => {
        if (!executionStatus) return
        const data = executionStatus
        // Update node statuses based on execution progress
        if (nodes.length > 0) {
            setNodes(currentNodes => currentNodes.map(node => {
                let status: NodeRunStatus | undefined = undefined;

                if (data.node_states && data.node_states[node.id]) {
                    const backendStatus = data.node_states[node.id].toLowerCase();
                    if (['pending', 'running', 'completed', 'failed', 'blocked', 'awaiting_approval', 'rejected', 'skipped'].includes(backendStatus)) {
                        status = backendStatus as NodeRunStatus;
                    }
                }

                if (!status) {
                    if (data.completed_nodes?.includes(node.id)) {
                        status = 'completed'
                    } else if (data.current_node_id === node.id) {
                        // A finished run that stopped here failed or was blocked at this node
                        status = data.status === 'failed' ? 'failed'
                            : data.status === 'blocked' ? 'blocked'
                                : 'running'
                    }
                }

                const errorMessage = status === 'failed' || status === 'blocked' || status === 'rejected'
                    ? data.error_message || undefined
                    : undefined

                if (status && (status !== node.data.status || errorMessage !== node.data.errorMessage)) {
                    return {
                        ...node,
                        data: {
                            ...node.data,
                            status,
                            errorMessage
                        }
                    }
                }
                return node
            }))
        }
    }, [executionStatus, nodes.length])

    // Update chain mutation
    const stopRunMutation = useMutation({
        mutationFn: (executionId: string) => cancelExecution(executionId),
        // Also after an error: the run may have continued or ended meanwhile.
        onSettled: () => {
            queryClient.invalidateQueries({ queryKey: ['executionStatus', selectedExecutionId] })
            queryClient.invalidateQueries({ queryKey: ['chainExecutions', chainId] })
        },
    })

    const updateMutation = useMutation({
        mutationFn: () => updateChain(chainId!, {
            name: editedName,
            description: editedDescription,
            max_cost_usd: Number(editedBudget) || null, // null removes the budget
        }),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['chain', chainId] })
            setEditMode(false)
        },
    })

    // Save chain structure mutation
    const saveChainMutation = useMutation({
        mutationFn: (data: { nodes: ChainNodeRequest[]; edges: ChainEdgeRequest[] }) =>
            updateChain(chainId!, data),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['chain', chainId] })
            alert('Chain saved successfully!')
        },
    })



    // Validate chain
    const handleValidate = async () => {
        try {
            const result = await validateChain(chainId!)
            setValidationResult(result)
        } catch (error: any) {
            setValidationResult({ is_valid: false, errors: [error.message] })
        }
    }



    // Save chain canvas
    const handleSaveCanvas = useCallback((savedNodes: Node[], savedEdges: Edge[]) => {
        // Convert React Flow nodes to chain nodes
        const chainNodes: ChainNodeRequest[] = savedNodes.map((node, index) => ({
            node_id: node.id,
            node_type: node.data.nodeType || 'agent',
            agent_id: node.data.agentId,
            label: node.data.label,
            position_x: node.position.x,
            position_y: node.position.y,
            config: node.data.config || {},
            order_index: index,
        }))

        // Convert React Flow edges to chain edges
        const chainEdges: ChainEdgeRequest[] = savedEdges.map((edge) => ({
            edge_id: edge.id,
            source_node_id: edge.source,
            target_node_id: edge.target,
            label: typeof edge.label === 'string' ? edge.label : undefined,
            condition: edge.data?.condition || {},
        }))

        saveChainMutation.mutate({ nodes: chainNodes, edges: chainEdges })
    }, [saveChainMutation])

    // Handle edge click
    const handleEdgeClick = useCallback((edge: Edge) => {
        setSelectedEdge(edge)
        setEdgeConfigDialogOpen(true)
    }, [])

    // Handle edge config save
    const handleEdgeConfigSave = (label: string, conditions: any[]) => {
        if (!selectedEdge) return

        setEdges((eds) =>
            eds.map((e) => {
                if (e.id === selectedEdge.id) {
                    return {
                        ...e,
                        label: label,
                        data: {
                            ...e.data,
                            condition: { rules: conditions },
                        },
                        // Update style if condition added/removed
                        style: conditions && conditions.length > 0
                            ? { stroke: '#ff9800', strokeDasharray: '5,5', strokeWidth: 2 }
                            : { stroke: '#007acc', strokeWidth: 2 }
                    }
                }
                return e
            })
        )
        setEdgeConfigDialogOpen(false)
        setSelectedEdge(null)
    }

    // Handle node click
    const handleNodeClick = useCallback((node: Node) => {
        setSelectedNode(node)
        setNodeConfigPanelOpen(true)
    }, [])

    // Handle node config save. The panel closes itself, except on Apply.
    const handleNodeConfigSave = (nodeId: string, updates: Partial<Node>) => {
        setNodes((nds) =>
            nds.map((n) => {
                if (n.id === nodeId) {
                    return { ...n, ...updates }
                }
                return n
            })
        )
    }

    // Add new node
    const handleAddNode = (agentId: string, agentName: string) => {
        const newNode: Node = {
            id: `node-${Date.now()}`,
            type: 'agentNode',
            position: { x: 250, y: nodes.length * 100 + 50 },
            data: {
                label: agentName,
                agentId: agentId,
                nodeType: 'agent',
                agentName: agentName,
            },
        }
        setNodes((nds) => [...nds, newNode])
        setAddNodeDialogOpen(false)
    }

    // Add a step where the workflow waits for a person
    const handleAddPersonStep = (nodeType: 'approval' | 'input') => {
        setNodes((nds) => [...nds, {
            id: `${nodeType}-${Date.now()}`,
            type: 'agentNode',
            position: { x: 250, y: nds.length * 100 + 50 },
            data: nodeType === 'approval'
                ? { label: 'Approval', nodeType, config: { on_reject: 'stop' } }
                : {
                    label: 'Input', nodeType,
                    config: { on_reject: 'stop', fields: [{ name: 'message', label: 'Message', type: 'multiline', required: true }] },
                },
        }])
        setAddNodeDialogOpen(false)
    }

    if (isLoading) {
        return (
            <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
                <CircularProgress />
            </Box>
        )
    }

    if (error || !chain) {
        return (
            <Box sx={{ p: 3 }}>
                <Alert severity="error">Chain not found</Alert>
            </Box>
        )
    }

    return (
        <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
            {/* Header */}
            <Box sx={{ p: 2, borderBottom: '1px solid #ddd', display: 'flex', alignItems: 'center', gap: 2 }}>
                <IconButton onClick={() => navigate('/chains')} size="small">
                    <ArrowBackIcon />
                </IconButton>

                {editMode ? (
                    <>
                        <TextField
                            label="Name"
                            value={editedName}
                            onChange={(e) => setEditedName(e.target.value)}
                            variant="outlined"
                            size="small"
                            sx={{ flex: 1 }}
                        />
                        <TextField
                            label="Cost budget per run (USD)"
                            type="number"
                            value={editedBudget}
                            onChange={(e) => setEditedBudget(e.target.value)}
                            inputProps={{ min: 0, max: 10000, step: 'any' }}
                            error={budgetInvalid}
                            helperText={budgetInvalid
                                ? 'From 0 to 10,000. Leave empty for no budget.'
                                : 'For the whole workflow. Needs models with a known price.'}
                            size="small"
                            sx={{ width: 300 }}
                        />
                    </>
                ) : (
                    <Typography variant="h6">{chain.name}</Typography>
                )}

                <Chip
                    label={chain.status}
                    color={chain.status === 'active' ? 'success' : 'default'}
                    size="small"
                />
                {!editMode && chain.max_cost_usd != null && (
                    <Chip label={`Budget $${chain.max_cost_usd} per run`} size="small" variant="outlined" />
                )}

                <Box sx={{ ml: 'auto', display: 'flex', gap: 1 }}>
                    {editMode ? (
                        <>
                            <Button
                                variant="outlined"
                                size="small"
                                onClick={() => {
                                    setEditMode(false)
                                    setEditedName(chain.name)
                                    setEditedDescription(chain.description || '')
                                    setEditedBudget(chain.max_cost_usd ? String(chain.max_cost_usd) : '')
                                }}
                            >
                                Cancel
                            </Button>
                            <Button
                                variant="contained"
                                size="small"
                                startIcon={<SaveIcon />}
                                onClick={() => updateMutation.mutate()}
                                disabled={updateMutation.isPending || budgetInvalid}
                            >
                                Save
                            </Button>
                        </>
                    ) : (
                        <>
                            <PermissionGuard permission={ACCESS.workflows.manage}>
                                <Button variant="outlined" size="small" onClick={() => setEditMode(true)}>
                                    Edit Info
                                </Button>
                            </PermissionGuard>
                            <Button variant="outlined" size="small" onClick={handleValidate}>
                                Validate
                            </Button>

                            <PermissionGuard permission={ACCESS.workflows.execute}>
                                <Button
                                    variant="contained"
                                    color="secondary"
                                    size="small"
                                    startIcon={<PlayArrowIcon />}
                                    onClick={() => setIsTestModalOpen(true)}
                                >
                                    Test Workflow
                                </Button>
                            </PermissionGuard>
                            <Button
                                variant="outlined"
                                size="small"
                                startIcon={<HistoryIcon />}
                                onClick={() => setShowExecutionPanel(!showExecutionPanel)}
                                color={showExecutionPanel ? 'primary' : 'inherit'}
                            >
                                History
                            </Button>
                            <Button
                                variant="outlined"
                                size="small"
                                startIcon={<CodeIcon />}
                                onClick={() => setIsUseApiModalOpen(true)}
                            >
                                API & Instructions
                            </Button>
                        </>
                    )}
                </Box>
            </Box>

            <Box sx={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
                {/* Chain Canvas */}
                <Box sx={{ flex: 1, position: 'relative' }}>
                    {executionStatus?.status === 'awaiting_approval' && (
                        <Box sx={{ position: 'absolute', top: 12, left: 12, right: 12, zIndex: 5, maxWidth: 560 }}>
                            <AwaitingApprovalNotice
                                title="This run waits for approval"
                                source={{ approvals: executionStatus.pending_approvals }}
                            />
                            <PermissionGuard permission={ACCESS.workflows.execute}>
                                <Button
                                    variant="contained"
                                    color="error"
                                    size="small"
                                    sx={{ mt: 1 }}
                                    disabled={stopRunMutation.isPending}
                                    onClick={() => stopRunMutation.mutate(executionStatus.execution_id)}
                                >
                                    Stop run
                                </Button>
                            </PermissionGuard>
                        </Box>
                    )}
                    {executionStatus?.status === 'cancelled' && executionStatus.error_message && (
                        <Box sx={{ position: 'absolute', top: 12, left: 12, right: 12, zIndex: 5, maxWidth: 560 }}>
                            <Alert severity="warning">{executionStatus.error_message}</Alert>
                        </Box>
                    )}
                    {executionStatus?.status === 'blocked' && (
                        <Box sx={{ position: 'absolute', top: 12, left: 12, right: 12, zIndex: 5, maxWidth: 560 }}>
                            <BlockedRunNotice
                                title="This run was blocked by guardrails"
                                errorMessage={executionStatus.error_message}
                            />
                        </Box>
                    )}
                    <ChainCanvas
                        nodes={nodes}
                        edges={edges}
                        onNodesChange={setNodes}
                        onEdgesChange={setEdges}
                        onSave={canManage ? handleSaveCanvas : undefined}
                        onAddNode={canManage ? () => setAddNodeDialogOpen(true) : undefined}
                        onEdgeClick={handleEdgeClick}
                        onNodeClick={handleNodeClick}
                    />
                </Box>

                {/* Execution History Panel */}
                {showExecutionPanel && (
                    <Paper
                        elevation={3}
                        sx={{
                            width: 320,
                            borderLeft: '1px solid #ddd',
                            display: 'flex',
                            flexDirection: 'column',
                            zIndex: 10
                        }}
                    >
                        <Box sx={{ p: 2, borderBottom: '1px solid #eee', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <Typography variant="subtitle2">Execution History</Typography>
                            <IconButton size="small" onClick={() => setShowExecutionPanel(false)}>
                                <ArrowBackIcon sx={{ transform: 'rotate(180deg)' }} fontSize="small" />
                            </IconButton>
                        </Box>

                        <ExecutionHistory
                            executions={executions}
                            selectedExecutionId={selectedExecutionId || undefined}
                            onSelectExecution={setSelectedExecutionId}
                            isLoading={isLoadingExecutions}
                            onRefresh={refetchExecutions}
                        />
                        {selectedExecutionId && executionStatus && (
                            <Box sx={{ p: 1.5, borderTop: '1px solid #eee' }}>
                                <RunGuardrails
                                    kind="workflow"
                                    executionId={selectedExecutionId}
                                    status={executionStatus.status}
                                    nodeLabels={Object.fromEntries((chain?.nodes || []).map(n => [n.node_id, n.label]))}
                                />
                            </Box>
                        )}
                    </Paper>
                )}
            </Box>

            {/* Validation Results */}
            {
                validationResult && (
                    <Paper sx={{ position: 'absolute', bottom: 20, right: 20, p: 2, maxWidth: 400, zIndex: 1000 }}>
                        <Alert severity={validationResult.is_valid ? 'success' : 'error'}>
                            {validationResult.is_valid ? (
                                'Chain is valid!'
                            ) : (
                                <>
                                    <Typography variant="body2" fontWeight="bold">Errors:</Typography>
                                    {validationResult.errors.map((error: string, idx: number) => (
                                        <Typography key={idx} variant="body2">• {error}</Typography>
                                    ))}
                                </>
                            )}
                        </Alert>
                    </Paper>
                )
            }

            {/* Add Node Dialog */}
            <Dialog open={addNodeDialogOpen} onClose={() => setAddNodeDialogOpen(false)} maxWidth="sm" fullWidth>
                <DialogTitle>Add Node</DialogTitle>
                <DialogContent>
                    <List>
                        <ListItemButton onClick={() => handleAddPersonStep('approval')} divider>
                            <ListItemText
                                primary="Approval step"
                                secondary="The workflow waits here until a person approves or rejects"
                            />
                        </ListItemButton>
                        <ListItemButton onClick={() => handleAddPersonStep('input')} divider>
                            <ListItemText
                                primary="Input step"
                                secondary="The workflow waits here until a person fills in or edits the fields you choose"
                            />
                        </ListItemButton>
                        {agents.map((agent) => (
                            <ListItemButton
                                key={agent.id}
                                onClick={() => handleAddNode(agent.id, agent.name)}
                            >
                                <ListItemText
                                    primary={agent.name}
                                    secondary={agent.description || 'No description'}
                                />
                            </ListItemButton>
                        ))}
                    </List>
                </DialogContent>
                <DialogActions>
                    <Button onClick={() => setAddNodeDialogOpen(false)}>Cancel</Button>
                </DialogActions>
            </Dialog>

            {/* Node Configuration Panel */}
            {
                nodeConfigPanelOpen && selectedNode && (
                    <Box
                        sx={{
                            position: 'fixed',
                            top: 48,
                            right: 0,
                            height: 'calc(100vh - 48px)',
                            zIndex: 1300,
                            backgroundColor: '#fafafa',
                            boxShadow: '-2px 0 8px rgba(0,0,0,0.1)'
                        }}
                    >
                        <NodeConfigPanel
                            node={selectedNode}
                            agents={agents}
                            onClose={() => {
                                setNodeConfigPanelOpen(false)
                                setSelectedNode(null)
                            }}
                            onSave={handleNodeConfigSave}
                        />
                    </Box>
                )
            }

            {/* Edge Configuration Dialog */}
            <EdgeConditionDialog
                open={edgeConfigDialogOpen}
                initialLabel={selectedEdge?.label as string || ''}
                initialConditions={selectedEdge?.data?.condition?.rules || []}
                onClose={() => {
                    setEdgeConfigDialogOpen(false)
                    setSelectedEdge(null)
                }}
                onSave={handleEdgeConfigSave}

            />

            {/* Test Workflow Modal */}
            <TestWorkflowModal
                open={isTestModalOpen}
                onClose={() => setIsTestModalOpen(false)}
                chain={chain}
            />

            {/* Use as API Modal */}
            <UseAsApiModal
                open={isUseApiModalOpen}
                onClose={() => setIsUseApiModalOpen(false)}
                chain={chain}
            />
        </Box >
    )
}

export default ChainDetailWorkspace
