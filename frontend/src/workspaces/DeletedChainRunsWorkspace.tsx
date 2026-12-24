import React, { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Alert, Box, Button, Chip, CircularProgress, IconButton, Paper, Typography } from '@mui/material'
import { ArrowBack as BackIcon } from '@mui/icons-material'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { getChainExecutions, getDeletedChain, getExecution } from '../api/chains'
import ExecutionHistory from '../components/chain/ExecutionHistory'
import NodeOutputs from '../components/chain/NodeOutputs'
import RestoreChainButton from '../components/chain/RestoreChainButton'
import BlockedRunNotice from '../components/guardrails/BlockedRunNotice'
import RunGuardrails from '../components/guardrails/RunGuardrails'
import { errorMessage } from '../hooks/useMCPServers'
import { DELETED_CHAINS_KEY, useRestoreChain } from '../hooks/useRestoreChain'
import type { Chain } from '../types/chain'
import { isBlockedRecord } from '../utils/guardrails'

const PAGE = 50
const MAX_RUNS = 500 // the API's limit

/** The past runs of a deleted workflow, to read only. */
const DeletedChainRunsWorkspace: React.FC = () => {
    const { chainId = '' } = useParams<{ chainId: string }>()
    const navigate = useNavigate()
    const [limit, setLimit] = useState(PAGE)
    const [runId, setRunId] = useState<string | null>(null)
    const [restored, setRestored] = useState<string | null>(null)

    const { data: chain, error } = useQuery({
        queryKey: [...DELETED_CHAINS_KEY, chainId],
        queryFn: () => getDeletedChain(chainId),
        enabled: !restored, // it is no longer a deleted workflow then
    })
    const runs = useQuery({
        queryKey: ['chainExecutions', chainId, limit],
        queryFn: () => getChainExecutions(chainId, { limit }),
        placeholderData: keepPreviousData,
    })
    const { data: run, error: runError } = useQuery({
        queryKey: ['executionDetails', runId],
        queryFn: () => getExecution(runId!),
        enabled: !!runId,
    })
    const { restore, isPending, error: restoreError, reset } = useRestoreChain(setRestored)

    if (!chain) {
        return (
            <Box sx={{ p: 3 }}>
                {error
                    ? <Alert severity="error" action={<Button onClick={() => navigate('/chains/deleted')}>Deleted workflows</Button>}>
                        {errorMessage(error, 'Could not load the workflow')}
                    </Alert>
                    : <CircularProgress />}
            </Box>
        )
    }

    const nodes = chain.nodes as Chain['nodes']
    return (
        <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
            <Box sx={{ p: 2, display: 'flex', alignItems: 'center', gap: 2 }}>
                <IconButton size="small" onClick={() => navigate('/chains/deleted')} aria-label="Back to deleted workflows">
                    <BackIcon />
                </IconButton>
                <Typography variant="h6">{chain.name}</Typography>
                {!restored && <Chip label="deleted" size="small" color="error" variant="outlined" />}
                <Box sx={{ ml: 'auto' }}>
                    {!restored && <RestoreChainButton chain={chain} disabled={isPending} onRestore={() => restore(chain)} />}
                </Box>
            </Box>
            {restored && (
                <Alert
                    severity="success"
                    sx={{ mx: 2, mb: 2 }}
                    action={<Button color="inherit" size="small" onClick={() => navigate(`/chains/${chainId}`)}>Open workflow</Button>}
                >
                    {restored}
                </Alert>
            )}
            {!!restoreError && (
                <Alert severity="error" onClose={reset} sx={{ mx: 2, mb: 2 }}>
                    {errorMessage(restoreError, 'Could not restore the workflow')}
                </Alert>
            )}

            <Box sx={{ flex: 1, display: 'flex', overflow: 'hidden', gap: 2, px: 2, pb: 2 }}>
                <Paper sx={{ width: 340, display: 'flex', flexDirection: 'column' }}>
                    {runs.error ? (
                        <Alert severity="error">{errorMessage(runs.error, 'Could not load the runs')}</Alert>
                    ) : (
                        <Box sx={{ flex: 1, minHeight: 0 }}>
                            <ExecutionHistory
                                executions={runs.data ?? []}
                                selectedExecutionId={runId ?? undefined}
                                onSelectExecution={setRunId}
                                isLoading={runs.isFetching}
                                onRefresh={() => runs.refetch()}
                            />
                        </Box>
                    )}
                    {runs.data && runs.data.length >= limit && limit < MAX_RUNS && (
                        <Button onClick={() => setLimit(Math.min(limit * 2, MAX_RUNS))}>Show older runs</Button>
                    )}
                </Paper>

                <Paper sx={{ flex: 1, p: 2, overflow: 'auto' }}>
                    {!runId ? (
                        <Typography color="text.secondary">Select a run to see what each step did.</Typography>
                    ) : runError ? (
                        <Alert severity="error">{errorMessage(runError, 'Could not load the run')}</Alert>
                    ) : !run ? (
                        <CircularProgress size={24} />
                    ) : (
                        <>
                            {run.status === 'blocked' ? (
                                <Box sx={{ mb: 2 }}>
                                    <BlockedRunNotice
                                        title="This run was blocked by guardrails"
                                        source={Object.values(run.node_results || {}).find(isBlockedRecord)}
                                        errorMessage={run.error_message}
                                    />
                                </Box>
                            ) : run.error_message && (
                                <Alert severity={run.status === 'cancelled' ? 'warning' : 'error'} sx={{ mb: 2 }}>
                                    {run.error_message}
                                </Alert>
                            )}
                            <Typography variant="subtitle2">Input</Typography>
                            <Box component="pre" sx={{ mt: 0.5, mb: 2, whiteSpace: 'pre-wrap', fontSize: '0.85rem' }}>
                                {JSON.stringify(run.input_data, null, 2)}
                            </Box>
                            <NodeOutputs execution={run} nodes={nodes} />
                            <RunGuardrails
                                kind="workflow"
                                executionId={run.id}
                                status={run.status}
                                nodeLabels={Object.fromEntries(nodes.map(node => [node.node_id, node.label]))}
                            />
                        </>
                    )}
                </Paper>
            </Box>
        </Box>
    )
}

export default DeletedChainRunsWorkspace
