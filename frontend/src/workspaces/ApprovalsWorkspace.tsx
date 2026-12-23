import React, { useEffect, useState } from 'react'
import {
    Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle,
    Paper, Tab, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Tabs, TextField,
    Tooltip, Typography,
} from '@mui/material'
import { Check as ApproveIcon, Close as RejectIcon, EditNote as InputIcon, Refresh as RefreshIcon } from '@mui/icons-material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { approveToolCall, listToolApprovals, rejectToolCall, ToolApproval, ToolApprovalStatus } from '../api/toolApprovals'
import { APPROVALS_QUERY_KEY, PENDING_APPROVALS_COUNT_KEY } from '../hooks/usePendingApprovals'
import { formatArguments, isInputStep, isWorkflowStep } from '../utils/approvals'
import { answersFromDraft, isMissingAnswers, startingDraft, type StepInputDraft } from '../utils/stepInput'
import StepInputForm from '../components/approvals/StepInputForm'

const POLL_MS = 10000

const STATUS_COLOR: Record<string, 'default' | 'info' | 'success' | 'error' | 'warning'> = {
    pending: 'info',
    approved: 'success',
    rejected: 'error',
    expired: 'warning',
}

function errorText(error: unknown): string {
    const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    return typeof detail === 'string' ? detail : 'Request failed'
}

/** An input step is answered or declined, not approved or rejected. */
const statusLabel = (a: ToolApproval): string =>
    isInputStep(a) ? ({ approved: 'answered', rejected: 'declined' } as Record<string, string>)[a.status] ?? a.status : a.status

const when = (value?: string | null) => (value ? new Date(value).toLocaleString() : '')

interface Decision {
    approval: ToolApproval
    approve: boolean
}

/** Tool calls and workflow steps that wait for a person, and the decisions made on earlier ones. */
const ApprovalsWorkspace: React.FC = () => {
    const queryClient = useQueryClient()
    const [tab, setTab] = useState<'pending' | 'all'>('pending')
    const [decision, setDecision] = useState<Decision | null>(null)
    const [reason, setReason] = useState('')
    const [draft, setDraft] = useState<StepInputDraft>({})
    const [message, setMessage] = useState<{ severity: 'success' | 'error', text: string } | null>(null)

    const status: ToolApprovalStatus | undefined = tab === 'pending' ? 'pending' : undefined
    const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
        queryKey: [...APPROVALS_QUERY_KEY, tab],
        queryFn: () => listToolApprovals(status, 100),
        refetchInterval: POLL_MS,
    })

    // Keep the navigation badge in step with the list, which refreshes more often.
    const waiting = tab === 'pending' ? data?.total : undefined
    useEffect(() => {
        if (waiting !== undefined) queryClient.setQueryData(PENDING_APPROVALS_COUNT_KEY, waiting)
    }, [queryClient, waiting])

    const decide = useMutation({
        mutationFn: ({ approval, approve }: Decision) =>
            approve && isInputStep(approval)
                ? approveToolCall(approval.id, undefined, answersFromDraft(approval.input_fields ?? [], draft))
                : (approve ? approveToolCall : rejectToolCall)(approval.id, reason.trim() || undefined),
        onSuccess: (result) => {
            setMessage({
                severity: 'success',
                text: isWorkflowStep(result)
                    ? `${result.tool_name} ${statusLabel(result)}.`
                    : `${result.tool_name} ${result.status}. The run continues in the background.`,
            })
            setDecision(null)
            setReason('')
            queryClient.invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
        },
        onError: (e, { approval, approve }) => {
            // Answers the server refused stay in the form, to be corrected.
            const refused = (e as { response?: { status?: number } })?.response?.status === 422
            if (!(refused && approve && isInputStep(approval))) setDecision(null)
            setMessage({ severity: 'error', text: errorText(e) })
            queryClient.invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
        },
    })

    const answer = (approval: ToolApproval) => {
        setDraft(startingDraft(approval.input_fields ?? []))
        decide.reset()
        setDecision({ approval, approve: true })
    }

    const items = data?.items ?? []
    const fields = decision?.approve && isInputStep(decision.approval) ? decision.approval.input_fields ?? [] : null
    const verb = !decision?.approve
        ? decision && isInputStep(decision.approval) ? 'Decline' : 'Reject'
        : fields ? 'Answer' : 'Approve'

    return (
        <Box sx={{ p: 3, height: '100%', overflow: 'auto' }}>
            <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1 }}>
                <Typography variant="h5" sx={{ color: '#cccccc' }}>Approvals</Typography>
                <Tooltip title="Refresh">
                    <span>
                        <Button size="small" startIcon={<RefreshIcon />} onClick={() => refetch()} disabled={isFetching}>
                            Refresh
                        </Button>
                    </span>
                </Tooltip>
            </Box>
            <Typography variant="body2" sx={{ color: '#969696', mb: 2 }}>
                Agents stop and wait here before they run a tool marked &ldquo;Needs approval&rdquo;. Approving runs the call
                once; rejecting tells the agent it was not run. Workflows also wait here at their approval steps: approving
                lets the workflow continue, rejecting stops it unless the step says otherwise. Input steps wait here for
                someone to fill in their fields.
            </Typography>

            <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2 }}>
                <Tab value="pending" label={`Waiting${tab === 'pending' && data ? ` (${data.total})` : ''}`} />
                <Tab value="all" label="All" />
            </Tabs>

            {message && (
                <Alert severity={message.severity} onClose={() => setMessage(null)} sx={{ mb: 2 }}>
                    {message.text}
                </Alert>
            )}
            {isError && <Alert severity="error" sx={{ mb: 2 }}>{errorText(error)}</Alert>}

            {isLoading ? (
                <Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}><CircularProgress /></Box>
            ) : items.length === 0 ? (
                <Typography sx={{ color: '#969696' }}>
                    {tab === 'pending' ? 'Nothing is waiting for approval.' : 'Nothing has needed approval yet.'}
                </Typography>
            ) : (
                <TableContainer component={Paper} sx={{ backgroundColor: '#252526' }}>
                    <Table size="small">
                        <TableHead>
                            <TableRow>
                                <TableCell>Tool or step</TableCell>
                                <TableCell>Details</TableCell>
                                <TableCell>Agent or workflow</TableCell>
                                <TableCell>Requested</TableCell>
                                <TableCell>Status</TableCell>
                                <TableCell align="right">Decision</TableCell>
                            </TableRow>
                        </TableHead>
                        <TableBody>
                            {items.map((a) => (
                                <TableRow key={a.id} data-testid="approval-row">
                                    <TableCell>
                                        <Chip size="small" label={a.tool_name} />
                                        {isWorkflowStep(a) && (
                                            <Typography variant="caption" component="div" sx={{ color: '#969696' }}>
                                                {isInputStep(a) ? 'workflow input' : 'workflow step'}
                                            </Typography>
                                        )}
                                    </TableCell>
                                    <TableCell sx={{ fontFamily: 'monospace', fontSize: '0.75rem', maxWidth: 360, wordBreak: 'break-all' }}>
                                        {a.instructions && (
                                            <Typography variant="body2" sx={{ mb: 0.5 }}>{a.instructions}</Typography>
                                        )}
                                        <Tooltip title={<pre style={{ margin: 0 }}>{JSON.stringify(a.arguments, null, 2)}</pre>}>
                                            <span>{formatArguments(a.arguments)}</span>
                                        </Tooltip>
                                        {a.input_values && (
                                            <Tooltip title={<pre style={{ margin: 0 }}>{JSON.stringify(a.input_values, null, 2)}</pre>}>
                                                <Box sx={{ mt: 0.5 }}>Answers: {formatArguments(a.input_values)}</Box>
                                            </Tooltip>
                                        )}
                                    </TableCell>
                                    <TableCell>
                                        {a.agent_name || (isWorkflowStep(a) && a.chain_name) || '—'}
                                        {a.chain_node_id && !isWorkflowStep(a) && (
                                            <Typography variant="caption" component="div" sx={{ color: '#969696' }}>
                                                {a.chain_name ? `${a.chain_name}, ` : ''}workflow node {a.chain_node_id}
                                            </Typography>
                                        )}
                                    </TableCell>
                                    <TableCell>
                                        {when(a.created_at)}
                                        <Typography variant="caption" component="div" sx={{ color: '#969696' }}>
                                            {a.requested_by_email || 'unknown user'}
                                            {a.status === 'pending' && a.expires_at ? ` · expires ${when(a.expires_at)}` : ''}
                                        </Typography>
                                    </TableCell>
                                    <TableCell>
                                        <Chip size="small" label={statusLabel(a)} color={STATUS_COLOR[a.status] || 'default'} />
                                        {a.decided_at && a.status !== 'pending' && (
                                            <Typography variant="caption" component="div" sx={{ color: '#969696' }}>
                                                {a.decided_by_email ? `${a.decided_by_email}, ` : ''}{when(a.decided_at)}
                                                {a.decision_reason ? ` · ${a.decision_reason}` : ''}
                                            </Typography>
                                        )}
                                    </TableCell>
                                    <TableCell align="right">
                                        {a.status === 'pending' && (
                                            <Box sx={{ display: 'flex', gap: 1, justifyContent: 'flex-end' }}>
                                                <Button size="small" variant="contained" color="success"
                                                    startIcon={isInputStep(a) ? <InputIcon /> : <ApproveIcon />}
                                                    onClick={() => (isInputStep(a) ? answer(a) : setDecision({ approval: a, approve: true }))}>
                                                    {isInputStep(a) ? 'Answer' : 'Approve'}
                                                </Button>
                                                <Button size="small" variant="outlined" color="error" startIcon={<RejectIcon />}
                                                    onClick={() => setDecision({ approval: a, approve: false })}>
                                                    {isInputStep(a) ? 'Decline' : 'Reject'}
                                                </Button>
                                            </Box>
                                        )}
                                    </TableCell>
                                </TableRow>
                            ))}
                        </TableBody>
                    </Table>
                </TableContainer>
            )}

            <Dialog open={!!decision} onClose={() => !decide.isPending && setDecision(null)} fullWidth maxWidth="sm">
                <DialogTitle>
                    {fields ? decision?.approval.tool_name : `${verb} ${decision?.approval.tool_name}?`}
                </DialogTitle>
                <DialogContent>
                    <Typography variant="body2" sx={{ mb: 1 }}>
                        {fields
                            ? 'The workflow continues with your answers.'
                            : decision && isWorkflowStep(decision.approval)
                            ? decision.approve
                                ? 'The workflow continues with the data below. Your reason is passed along.'
                                : 'The workflow stops here, unless this step is set to continue with the decision.'
                            : decision?.approve
                                ? 'The tool runs once with these arguments, then the agent carries on.'
                                : 'The tool does not run. The agent is told it was rejected, with your reason.'}
                    </Typography>
                    {decision?.approval.instructions && (
                        <Alert severity="info" sx={{ mb: 1 }}>{decision.approval.instructions}</Alert>
                    )}
                    <Box component="pre" sx={{ fontSize: '0.75rem', p: 1, backgroundColor: 'rgba(0,0,0,0.2)', overflow: 'auto', maxHeight: 200 }}>
                        {JSON.stringify(decision?.approval.arguments ?? {}, null, 2)}
                    </Box>
                    {fields ? (
                        <>
                            {decide.isError && <Alert severity="error" sx={{ mb: 1 }}>{errorText(decide.error)}</Alert>}
                            <StepInputForm fields={fields} draft={draft} onChange={setDraft} disabled={decide.isPending} />
                        </>
                    ) : (
                        <TextField
                            fullWidth
                            size="small"
                            label="Reason (optional)"
                            value={reason}
                            onChange={(e) => setReason(e.target.value)}
                            inputProps={{ maxLength: 2000 }}
                            sx={{ mt: 1 }}
                        />
                    )}
                </DialogContent>
                <DialogActions>
                    <Button onClick={() => setDecision(null)} disabled={decide.isPending}>Cancel</Button>
                    <Button
                        variant="contained"
                        color={decision?.approve ? 'success' : 'error'}
                        disabled={decide.isPending || (!!fields && isMissingAnswers(fields, draft))}
                        onClick={() => decision && decide.mutate(decision)}
                    >
                        {fields ? 'Submit' : verb}
                    </Button>
                </DialogActions>
            </Dialog>
        </Box>
    )
}

export default ApprovalsWorkspace
