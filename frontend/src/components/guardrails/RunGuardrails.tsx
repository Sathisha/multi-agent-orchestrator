import React, { useId, useState } from 'react'
import { Box, ButtonBase, Chip, Collapse, Typography } from '@mui/material'
import { ExpandLess, ExpandMore, Shield as ShieldIcon } from '@mui/icons-material'
import { useQuery } from '@tanstack/react-query'

import { getRunGuardrails, RunKind } from '../../api/guardrails'
import { formatGuardrailCategory } from '../../utils/guardrails'
import { describeCheckedItem, GuardrailOutcome, guardrailOutcome, summarizeDecisions } from '../../utils/runGuardrails'

interface RunGuardrailsProps {
    kind: RunKind
    executionId: string
    /** The run's status. The checks are loaded again when it changes, and now and then while it runs. */
    status?: string
    /** Workflow step names by node id. */
    nodeLabels?: Record<string, string>
}

const OUTCOME_COLOR: Record<GuardrailOutcome, 'success' | 'info' | 'warning' | 'error'> = {
    allowed: 'success',
    redacted: 'info',
    dropped: 'warning',
    blocked: 'error',
    'check failed': 'error',
}

const isRunning = (status?: string) => status === 'running' || status === 'pending'

/** What the guardrails checked in one run and decided: a summary line that opens into the full list. */
const RunGuardrails: React.FC<RunGuardrailsProps> = ({ kind, executionId, status, nodeLabels }) => {
    const [open, setOpen] = useState(false)
    const listId = useId()
    const { data: decisions, isError } = useQuery({
        queryKey: ['runGuardrails', kind, executionId, status],
        queryFn: () => getRunGuardrails(kind, executionId),
        // Only within one run: another run's checks must never show, even briefly.
        placeholderData: (previous, query) => query?.queryKey[2] === executionId ? previous : undefined,
        refetchInterval: isRunning(status) ? 10000 : false,
    })

    if (isError) {
        return <Typography variant="caption" color="error" component="div">Guardrail checks could not be loaded.</Typography>
    }
    if (!decisions) return null
    if (decisions.length === 0) {
        return (
            <Typography variant="caption" component="div" sx={{ opacity: 0.7 }}>
                {isRunning(status) ? 'No guardrail checks recorded yet.' : 'No guardrail checks recorded for this run.'}
            </Typography>
        )
    }

    return (
        <Box data-testid="run-guardrails">
            <ButtonBase
                onClick={() => setOpen(!open)}
                aria-expanded={open}
                aria-controls={listId}
                sx={{ gap: 0.5, borderRadius: 1, textAlign: 'left' }}
            >
                <ShieldIcon sx={{ fontSize: 14 }} />
                <Typography variant="caption">Guardrails: {summarizeDecisions(decisions)}</Typography>
                {open ? <ExpandLess sx={{ fontSize: 16 }} /> : <ExpandMore sx={{ fontSize: 16 }} />}
            </ButtonBase>
            <Collapse in={open} id={listId} unmountOnExit>
                <Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0, mt: 0.5, maxHeight: 260, overflowY: 'auto' }}>
                    {decisions.map((d, i) => {
                        const outcome = guardrailOutcome(d)
                        const step = d.node_id ? nodeLabels?.[d.node_id] || d.node_id : null
                        const categories = (d.categories || [])
                            .filter(c => c !== 'guardrail_unavailable')
                            .map(formatGuardrailCategory)
                        const providers = (d.providers || []).map(p => p.error ? `${p.provider} (failed)` : p.provider)
                        return (
                            <Box component="li" key={i} sx={{ display: 'flex', alignItems: 'flex-start', gap: 1, py: 0.5 }}>
                                <Chip
                                    label={outcome}
                                    size="small"
                                    color={OUTCOME_COLOR[outcome]}
                                    variant={outcome === 'allowed' ? 'outlined' : 'filled'}
                                    sx={{ height: 18, fontSize: '0.65rem', flexShrink: 0 }}
                                />
                                <Box sx={{ minWidth: 0 }}>
                                    <Typography variant="caption" component="div" sx={{ wordBreak: 'break-word' }}>
                                        {step && <strong>{step}: </strong>}
                                        {describeCheckedItem(d.label || '')}
                                        {categories.length > 0 && ` · ${categories.join(', ')}`}
                                    </Typography>
                                    {providers.length > 0 && (
                                        <Typography variant="caption" component="div" sx={{ opacity: 0.7, fontSize: '0.65rem' }}>
                                            Checked by {providers.join(', ')}
                                            {d.duration_ms != null && ` in ${Math.round(d.duration_ms)} ms`}
                                        </Typography>
                                    )}
                                </Box>
                            </Box>
                        )
                    })}
                </Box>
            </Collapse>
        </Box>
    )
}

export default RunGuardrails
