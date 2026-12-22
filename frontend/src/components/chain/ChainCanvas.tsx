import React, { useCallback, useMemo } from 'react'
import ReactFlow, {
    Node,
    Edge,
    Controls,
    Background,
    BackgroundVariant,
    MiniMap,
    NodeChange,
    EdgeChange,
    applyNodeChanges,
    applyEdgeChanges,
    addEdge,
    Connection,
    ConnectionMode,
    Panel,
    MarkerType,
} from 'reactflow'
import 'reactflow/dist/style.css'
import { Box, IconButton, Tooltip } from '@mui/material'
import { Add as AddIcon, Save as SaveIcon, Delete as DeleteIcon } from '@mui/icons-material'
import AgentNode from './AgentNode'

interface ChainCanvasProps {
    nodes: Node[]
    edges: Edge[]
    /** State setters of the parent, which owns the graph. */
    onNodesChange?: React.Dispatch<React.SetStateAction<Node[]>>
    onEdgesChange?: React.Dispatch<React.SetStateAction<Edge[]>>
    onSave?: (nodes: Node[], edges: Edge[]) => void
    onAddNode?: () => void
    onEdgeClick?: (edge: Edge) => void
    onNodeClick?: (node: Node) => void
    readonly?: boolean
}

const ChainCanvas: React.FC<ChainCanvasProps> = ({
    nodes,
    edges,
    onNodesChange,
    onEdgesChange,
    onSave,
    onAddNode,
    onEdgeClick,
    onNodeClick,
    readonly = false,
}) => {
    // Custom node types
    const nodeTypes = useMemo(
        () => ({
            agentNode: AgentNode,
        }),
        []
    )

    // Every change is a functional update of the parent's state. A second copy of the graph
    // here would hand older versions back to the parent and undo deletions and connections.
    const handleNodesChange = useCallback(
        (changes: NodeChange[]) => onNodesChange?.((nds) => applyNodeChanges(changes, nds)),
        [onNodesChange]
    )

    const handleEdgesChange = useCallback(
        (changes: EdgeChange[]) => onEdgesChange?.((eds) => applyEdgeChanges(changes, eds)),
        [onEdgesChange]
    )

    const onConnect = useCallback(
        (params: Connection) => {
            if (!readonly) onEdgesChange?.((eds) => addEdge(params, eds))
        },
        [readonly, onEdgesChange]
    )

    // Delete button of the toolbar. The Delete key arrives as changes, handled above.
    const handleDeleteSelected = () => {
        const deleted = new Set(nodes.filter((n) => n.selected).map((n) => n.id))
        onNodesChange?.((nds) => nds.filter((n) => !deleted.has(n.id)))
        // Connections of a deleted node go with it
        onEdgesChange?.((eds) => eds.filter((e) => !e.selected && !deleted.has(e.source) && !deleted.has(e.target)))
    }

    return (
        <Box sx={{ width: '100%', height: '100%', position: 'relative' }}>
            <ReactFlow
                nodes={nodes}
                edges={edges}
                onNodesChange={readonly ? undefined : handleNodesChange}
                onEdgesChange={readonly ? undefined : handleEdgesChange}
                onConnect={onConnect}
                nodeTypes={nodeTypes}
                connectionMode={ConnectionMode.Loose}
                fitView
                snapToGrid
                snapGrid={[15, 15]}
                defaultEdgeOptions={{
                    animated: true,
                    style: { stroke: '#007acc', strokeWidth: 2 },
                    type: 'smoothstep',
                    markerEnd: {
                        type: MarkerType.ArrowClosed,
                        color: '#007acc',
                        width: 20,
                        height: 20,
                    },
                }}
                nodesDraggable={!readonly}
                nodesConnectable={!readonly}
                elementsSelectable={!readonly}
                deleteKeyCode={readonly ? null : ['Delete', 'Backspace']}
                onEdgeClick={readonly ? undefined : (_, edge) => onEdgeClick && onEdgeClick(edge)}
                onNodeClick={readonly ? undefined : (_, node) => onNodeClick && onNodeClick(node)}
            >
                <Background
                    variant={BackgroundVariant.Dots}
                    gap={15}
                    size={1}
                    color="#3e3e42"
                    style={{ backgroundColor: '#1e1e1e' }}
                />
                <Controls showInteractive={!readonly} />
                <MiniMap
                    nodeColor={(node) => {
                        switch (node.type) {
                            case 'agentNode':
                                return '#007acc'
                            default:
                                return '#666'
                        }
                    }}
                    nodeStrokeWidth={3}
                    zoomable
                    pannable
                    maskColor="#252526dd"
                    style={{ backgroundColor: '#1e1e1e', border: '1px solid #3e3e42' }}
                />

                {/* Toolbar */}
                {!readonly && (
                    <Panel position="top-right">
                        <Box sx={{ display: 'flex', gap: 1, backgroundColor: 'white', p: 1, borderRadius: 1, boxShadow: 1 }}>
                            {onAddNode && (
                                <Tooltip title="Add Node">
                                    <IconButton
                                        size="small"
                                        onClick={onAddNode}
                                        sx={{ color: '#007acc' }}
                                    >
                                        <AddIcon />
                                    </IconButton>
                                </Tooltip>
                            )}
                            {onSave && (
                                <Tooltip title="Save Chain">
                                    <IconButton
                                        size="small"
                                        onClick={() => onSave(nodes, edges)}
                                        sx={{ color: '#007acc' }}
                                    >
                                        <SaveIcon />
                                    </IconButton>
                                </Tooltip>
                            )}
                            {nodes.some(n => n.selected) || edges.some(e => e.selected) ? (
                                <Tooltip title="Delete Selected (Delete key)">
                                    <IconButton
                                        size="small"
                                        onClick={handleDeleteSelected}
                                        sx={{ color: '#f44336' }}
                                    >
                                        <DeleteIcon />
                                    </IconButton>
                                </Tooltip>
                            ) : null}
                        </Box>
                    </Panel>
                )}
            </ReactFlow>
        </Box>
    )
}

export default ChainCanvas
