import React from 'react'
import { Alert, AlertTitle, Box, Chip, Typography } from '@mui/material'
import { GppBad as BlockedIcon } from '@mui/icons-material'
import { describeBlockedRun } from '../../utils/guardrails'

interface BlockedRunNoticeProps {
    /** Agent `output_data`, a chain node result, or chat message metadata. */
    source?: unknown
    errorMessage?: string | null
    title?: string
    /** Smaller layout for chat bubbles and lists. */
    dense?: boolean
}

/** Shows that guardrails stopped a run, with the reason the API gave. */
const BlockedRunNotice: React.FC<BlockedRunNoticeProps> = ({ source, errorMessage, title = 'Blocked by guardrails', dense }) => {
    const info = describeBlockedRun(source, errorMessage)
    return (
        <Alert
            severity="warning"
            icon={<BlockedIcon fontSize={dense ? 'small' : 'medium'} />}
            sx={{ py: dense ? 0.5 : 1, '& .MuiAlert-message': { width: '100%' } }}
            data-testid="blocked-run-notice"
        >
            <AlertTitle sx={{ mb: 0.5, fontSize: dense ? '0.8rem' : undefined }}>{title}</AlertTitle>
            <Typography variant={dense ? 'caption' : 'body2'} component="div">
                {info.summary}
            </Typography>
            {info.categories.length > 0 && (
                <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 1 }}>
                    {info.categories.map((c) => (
                        <Chip key={c} label={c} size="small" color="warning" variant="outlined" />
                    ))}
                </Box>
            )}
            {info.detail && !dense && (
                <Typography variant="caption" component="div" sx={{ mt: 1, opacity: 0.8, wordBreak: 'break-word' }}>
                    {info.detail}
                </Typography>
            )}
            {info.policyVersion && !dense && (
                <Typography variant="caption" component="div" sx={{ opacity: 0.6 }}>
                    Policy {info.policyVersion}
                </Typography>
            )}
        </Alert>
    )
}

export default BlockedRunNotice
