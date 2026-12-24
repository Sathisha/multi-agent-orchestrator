import React from 'react'
import { Alert, Link, Stack, Typography } from '@mui/material'
import { Link as RouterLink } from 'react-router-dom'
import type { ModelRetirement } from '../api/llmModels'
import { useModelRetirements } from '../hooks/useModelRetirements'
import { formatShutdownDate } from '../utils/modelRetirement'

type Usage = ModelRetirement['used_by'][number]

interface Props {
    /** List only what is used by agents or by workflow steps. Default: both, and unused configured models. */
    usedBy?: Usage['type']
    /** Only this agent's or workflow's own use, without links. */
    id?: string
}

const describe = (usage: Usage): string => {
    const notes = [usage.step && `step "${usage.step}"`, usage.role === 'fallback' && 'as fallback'].filter(Boolean)
    return notes.length ? `${usage.name} (${notes.join(', ')})` : usage.name
}

/** Warns about models OpenAI is shutting down and names the agents and workflows to change. */
const ModelRetirementAlert: React.FC<Props> = ({ usedBy, id }) => {
    const items = useModelRetirements()
        .map(retirement => ({
            retirement,
            usages: retirement.used_by.filter(u => (!usedBy || u.type === usedBy) && (!id || u.id === id)),
        }))
        .filter(({ usages }) => usages.length > 0 || (!usedBy && !id))
    if (items.length === 0) return null

    return (
        <Alert severity={items.some(i => i.retirement.is_shut_down) ? 'error' : 'warning'} sx={{ mb: 2 }}>
            <Stack spacing={1}>
                {items.map(({ retirement, usages }) => (
                    <div key={retirement.model}>
                        <Typography variant="body2">
                            {retirement.is_shut_down
                                ? <>OpenAI shut down <strong>{retirement.model}</strong> on {formatShutdownDate(retirement.shutdown_date)}. Runs that use it fail.</>
                                : <>OpenAI shuts down <strong>{retirement.model}</strong> on {formatShutdownDate(retirement.shutdown_date)}. Runs that use it will fail from then on.</>}
                            {' '}OpenAI recommends <strong>{retirement.replacement}</strong> instead
                            {retirement.replacement_configured ? '.' : ', which has to be added on the LLM Models page first.'}
                        </Typography>
                        {!id && usages.length > 0 && (
                            <Typography variant="body2">
                                Used by:{' '}
                                {usages.map((usage, index) => (
                                    <React.Fragment key={`${usage.type}-${usage.id}-${usage.step ?? ''}-${usage.role}-${index}`}>
                                        {index > 0 && ', '}
                                        <Link component={RouterLink} color="inherit" to={`/${usage.type === 'agent' ? 'agents' : 'chains'}/${usage.id}`}>
                                            {describe(usage)}
                                        </Link>
                                    </React.Fragment>
                                ))}
                            </Typography>
                        )}
                    </div>
                ))}
            </Stack>
        </Alert>
    )
}

export default ModelRetirementAlert
