import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, Typography } from '@mui/material'
import { History as RunsIcon } from '@mui/icons-material'
import { useQuery } from '@tanstack/react-query'
import { listDeletedChains } from '../api/chains'
import DeletedItemsPage from '../components/DeletedItemsPage'
import RestoreChainButton from '../components/chain/RestoreChainButton'
import { DELETED_CHAINS_KEY, useRestoreChain } from '../hooks/useRestoreChain'

const DeletedChainsWorkspace: React.FC = () => {
    const navigate = useNavigate()
    const [message, setMessage] = useState<string | null>(null)
    const { data: chains, error } = useQuery({ queryKey: DELETED_CHAINS_KEY, queryFn: listDeletedChains })
    const { restore, isPending, error: restoreError, reset } = useRestoreChain(setMessage)

    return (
        <DeletedItemsPage
            kind="workflows"
            backTo="/chains"
            explanation="Their runs are kept. A restored workflow is as it was, with the same status."
            items={chains}
            loadError={error}
            restoreError={restoreError}
            onCloseError={reset}
            message={message}
            onCloseMessage={() => setMessage(null)}
            detailsHeading="Runs"
            details={chain => (
                <>
                    {chain.execution_count}
                    {chain.deleted_agents.length > 0 && (
                        <Typography variant="body2" color="warning.main">
                            Uses deleted agents: {chain.deleted_agents.map(agent => agent.name).join(', ')}
                        </Typography>
                    )}
                </>
            )}
            actions={chain => (
                <>
                    <Button size="small" startIcon={<RunsIcon />} onClick={() => navigate(`/chains/deleted/${chain.id}`)}>
                        View runs
                    </Button>
                    <RestoreChainButton
                        chain={chain}
                        disabled={isPending}
                        onRestore={() => { setMessage(null); restore(chain) }}
                    />
                </>
            )}
        />
    )
}

export default DeletedChainsWorkspace
