import React from 'react'
import { Alert, AlertTitle, Box, Button, Chip, Typography } from '@mui/material'
import { HourglassTop as WaitingIcon } from '@mui/icons-material'
import { Link as RouterLink } from 'react-router-dom'
import { describePendingCalls, formatArguments, pendingCalls } from '../../utils/approvals'
import { usePermissions } from '../../hooks/usePermissions'
import { ACCESS } from '../../auth/permissions'

interface Props {
    /** Agent `output_data`, a chain node result, `node_results`, or chat message metadata. */
    source?: unknown
    title?: string
    /** Smaller layout for chat bubbles and lists. */
    dense?: boolean
}

/** Shows that a run waits for a person to approve a tool call or a workflow step. */
const AwaitingApprovalNotice: React.FC<Props> = ({ source, title = 'Waiting for approval', dense }) => {
    const calls = pendingCalls(source)
    const { hasPermission } = usePermissions()
    return (
        <Alert
            severity="info"
            icon={<WaitingIcon fontSize={dense ? 'small' : 'medium'} />}
            sx={{ py: dense ? 0.5 : 1, '& .MuiAlert-message': { width: '100%' } }}
            data-testid="awaiting-approval-notice"
        >
            <AlertTitle sx={{ mb: 0.5, fontSize: dense ? '0.8rem' : undefined }}>{title}</AlertTitle>
            <Typography variant={dense ? 'caption' : 'body2'} component="div">
                {describePendingCalls(calls)}
            </Typography>
            {!dense && calls.length > 0 && (
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5, mt: 1 }}>
                    {calls.map((c, i) => (
                        <Box key={c.id || i} sx={{ display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap' }}>
                            <Chip size="small" label={c.tool_name || 'tool'} />
                            {c.instructions && (
                                <Typography variant="caption">{c.instructions}</Typography>
                            )}
                            <Typography variant="caption" sx={{ fontFamily: 'monospace', wordBreak: 'break-all' }}>
                                {formatArguments(c.arguments)}
                            </Typography>
                        </Box>
                    ))}
                </Box>
            )}
            {hasPermission(ACCESS.approvals.decide) && (
                <Button component={RouterLink} to="/approvals" size="small" sx={{ mt: 1, px: 0 }}>
                    Open approvals
                </Button>
            )}
        </Alert>
    )
}

export default AwaitingApprovalNotice
