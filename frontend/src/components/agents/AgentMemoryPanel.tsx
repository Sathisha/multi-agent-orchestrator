import React, { useState } from 'react'
import {
    Alert, Box, Button, Card, CardContent, Chip, CircularProgress, Dialog, DialogActions,
    DialogContent, DialogContentText, DialogTitle, FormControl, IconButton, InputLabel,
    MenuItem, Pagination, Select, Stack, Tooltip, Typography
} from '@mui/material'
import { Delete, DeleteSweep, Psychology, Refresh } from '@mui/icons-material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, Schemas } from '../../api/typed'

export const MEMORY_PAGE_SIZE = 25
const MEMORY_TYPES = ['conversation', 'fact', 'preference', 'skill', 'context', 'episodic', 'semantic']

type Memory = Schemas['AgentMemoryResponse']

interface AgentMemoryPanelProps {
    agentId: string
    /** May delete memories (agent.manage). The backend enforces this too. */
    canManage: boolean
    /** Whether the agent recalls and stores memories during runs. */
    memoryEnabled?: boolean
}

function errorText(error: unknown): string {
    const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    return typeof detail === 'string' ? detail : 'Request failed'
}

/** Lists an agent's stored memories and lets managers delete one or all of them. */
const AgentMemoryPanel: React.FC<AgentMemoryPanelProps> = ({ agentId, canManage, memoryEnabled = true }) => {
    const queryClient = useQueryClient()
    const [page, setPage] = useState(1)
    const [memoryType, setMemoryType] = useState('')
    const [confirmClear, setConfirmClear] = useState(false)
    const [message, setMessage] = useState<{ severity: 'success' | 'error', text: string } | null>(null)

    const queryKey = ['agentMemories', agentId, memoryType, page]
    const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
        queryKey,
        queryFn: () => api.get('/api/v1/agents/{agent_id}/memories', {
            path: { agent_id: agentId },
            query: {
                limit: MEMORY_PAGE_SIZE,
                offset: (page - 1) * MEMORY_PAGE_SIZE,
                ...(memoryType ? { memory_type: memoryType } : {}),
            },
        }),
        enabled: !!agentId,
    })

    const invalidate = () => queryClient.invalidateQueries({ queryKey: ['agentMemories', agentId] })

    const deleteOne = useMutation({
        mutationFn: (memoryId: string) => api.delete('/api/v1/agents/{agent_id}/memories/{memory_id}', {
            path: { agent_id: agentId, memory_id: memoryId },
        }),
        onSuccess: () => {
            setMessage({ severity: 'success', text: 'Memory deleted' })
            invalidate()
        },
        onError: (e) => setMessage({ severity: 'error', text: errorText(e) }),
    })

    const clearAll = useMutation({
        mutationFn: () => api.delete('/api/v1/agents/{agent_id}/memories', { path: { agent_id: agentId } }),
        onSuccess: (result) => {
            setConfirmClear(false)
            setPage(1)
            setMessage({ severity: 'success', text: `Deleted ${result.deleted} memories` })
            invalidate()
        },
        onError: (e) => {
            setConfirmClear(false)
            setMessage({ severity: 'error', text: errorText(e) })
        },
    })

    const total = data?.total ?? 0
    const items: Memory[] = data?.items ?? []
    const pages = Math.max(1, Math.ceil(total / MEMORY_PAGE_SIZE))

    return (
        <Box sx={{ maxWidth: 900, mx: 'auto' }}>
            <Box sx={{ mb: 3, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 2 }}>
                <Box>
                    <Typography variant="h6" sx={{ color: '#e1e1e1', mb: 1 }}>Memory</Typography>
                    <Typography variant="body2" sx={{ color: '#969696' }}>
                        What this agent has remembered from earlier runs. Recalled memories are screened by the guardrails before the model sees them.
                    </Typography>
                </Box>
                <Stack direction="row" spacing={1} sx={{ flexShrink: 0 }}>
                    <Tooltip title="Refresh">
                        <span>
                            <IconButton aria-label="Refresh memories" onClick={() => refetch()} disabled={isFetching}>
                                <Refresh />
                            </IconButton>
                        </span>
                    </Tooltip>
                    {canManage && (
                        <Button
                            variant="outlined"
                            color="error"
                            startIcon={<DeleteSweep />}
                            disabled={total === 0 || clearAll.isPending}
                            onClick={() => setConfirmClear(true)}
                        >
                            Clear all
                        </Button>
                    )}
                </Stack>
            </Box>

            {!memoryEnabled && (
                <Alert severity="info" sx={{ mb: 2 }}>
                    Context memory is turned off for this agent, so runs don&apos;t store or recall memories. Existing ones are kept until you clear them.
                </Alert>
            )}
            {message && (
                <Alert severity={message.severity} sx={{ mb: 2 }} onClose={() => setMessage(null)}>
                    {message.text}
                </Alert>
            )}

            <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 2 }}>
                <FormControl size="small" sx={{ minWidth: 180 }}>
                    <InputLabel id="memory-type-label">Type</InputLabel>
                    <Select
                        labelId="memory-type-label"
                        label="Type"
                        value={memoryType}
                        onChange={(e) => { setMemoryType(e.target.value); setPage(1) }}
                    >
                        <MenuItem value="">All types</MenuItem>
                        {MEMORY_TYPES.map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
                    </Select>
                </FormControl>
                <Typography variant="caption" sx={{ color: '#969696' }}>
                    {total} {total === 1 ? 'memory' : 'memories'}
                </Typography>
            </Box>

            {isLoading ? (
                <Box sx={{ textAlign: 'center', py: 6 }}><CircularProgress size={28} /></Box>
            ) : isError ? (
                <Alert severity="error">Couldn&apos;t load memories: {errorText(error)}</Alert>
            ) : items.length === 0 ? (
                <Box sx={{ textAlign: 'center', py: 6 }}>
                    <Psychology sx={{ fontSize: 48, color: '#555', mb: 2 }} />
                    <Typography variant="body2" sx={{ color: '#969696' }}>No memories stored.</Typography>
                </Box>
            ) : (
                <Stack spacing={1}>
                    {items.map((m) => (
                        <Card key={m.id} sx={{ bgcolor: 'rgba(255, 255, 255, 0.02)', border: '1px solid rgba(255, 255, 255, 0.05)' }}>
                            <CardContent sx={{ display: 'flex', gap: 2, alignItems: 'flex-start', py: 1.5, '&:last-child': { pb: 1.5 } }}>
                                <Box sx={{ flex: 1, minWidth: 0 }}>
                                    <Typography variant="body2" sx={{ color: '#e1e1e1', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                                        {m.content}
                                    </Typography>
                                    <Stack direction="row" spacing={1} sx={{ mt: 1, flexWrap: 'wrap', alignItems: 'center' }}>
                                        <Chip label={m.memory_type} size="small" variant="outlined" />
                                        {typeof m.importance_score === 'number' && (
                                            <Typography variant="caption" sx={{ color: '#969696' }}>
                                                importance {m.importance_score.toFixed(2)}
                                            </Typography>
                                        )}
                                        {m.session_id && (
                                            <Typography variant="caption" sx={{ color: '#969696' }}>session {m.session_id}</Typography>
                                        )}
                                        <Typography variant="caption" sx={{ color: '#969696' }}>
                                            {new Date(m.created_at).toLocaleString()}
                                        </Typography>
                                    </Stack>
                                </Box>
                                {canManage && (
                                    <Tooltip title="Delete memory">
                                        <span>
                                            <IconButton
                                                size="small"
                                                aria-label="Delete memory"
                                                disabled={deleteOne.isPending}
                                                onClick={() => deleteOne.mutate(m.id)}
                                            >
                                                <Delete fontSize="small" />
                                            </IconButton>
                                        </span>
                                    </Tooltip>
                                )}
                            </CardContent>
                        </Card>
                    ))}
                </Stack>
            )}

            {pages > 1 && (
                <Box sx={{ display: 'flex', justifyContent: 'center', mt: 2 }}>
                    <Pagination count={pages} page={page} onChange={(_, p) => setPage(p)} size="small" />
                </Box>
            )}

            <Dialog open={confirmClear} onClose={() => setConfirmClear(false)}>
                <DialogTitle>Clear all memories?</DialogTitle>
                <DialogContent>
                    <DialogContentText>
                        This permanently deletes all {total} of this agent&apos;s memories, including the stored embeddings. The agent will no longer recall earlier conversations.
                    </DialogContentText>
                </DialogContent>
                <DialogActions>
                    <Button onClick={() => setConfirmClear(false)}>Cancel</Button>
                    <Button color="error" variant="contained" onClick={() => clearAll.mutate()} disabled={clearAll.isPending}>
                        Delete all
                    </Button>
                </DialogActions>
            </Dialog>
        </Box>
    )
}

export default AgentMemoryPanel
