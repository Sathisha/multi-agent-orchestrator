import React, { useState } from 'react'
import { Button } from '@mui/material'
import { RestoreFromTrash as RestoreIcon } from '@mui/icons-material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getDeletedAgents, restoreAgent } from '../api/agents'
import { ACCESS } from '../auth/permissions'
import DeletedItemsPage from '../components/DeletedItemsPage'
import PermissionGuard from '../components/PermissionGuard'
import { DELETED_AGENTS_KEY, DELETED_CHAINS_KEY } from '../hooks/useRestoreChain'
import { renamedNote } from '../utils/restore'

const DeletedAgentsWorkspace: React.FC = () => {
    const queryClient = useQueryClient()
    const [message, setMessage] = useState<string | null>(null)
    const { data: agents, error } = useQuery({ queryKey: DELETED_AGENTS_KEY, queryFn: getDeletedAgents })
    const restore = useMutation({
        mutationFn: restoreAgent,
        onMutate: () => setMessage(null),
        onSuccess: (agent) => setMessage(`Agent "${agent.renamed_from ?? agent.name}" is restored.${renamedNote(agent)}`),
        onSettled: () => {
            for (const queryKey of [DELETED_AGENTS_KEY, DELETED_CHAINS_KEY, ['agents']]) {
                queryClient.invalidateQueries({ queryKey })
            }
        },
    })

    return (
        <DeletedItemsPage
            kind="agents"
            backTo="/agents"
            explanation="A restored agent keeps its configuration, roles, knowledge sources and memories."
            items={agents}
            loadError={error}
            restoreError={restore.error}
            onCloseError={restore.reset}
            message={message}
            onCloseMessage={() => setMessage(null)}
            detailsHeading="Type"
            details={agent => agent.type}
            actions={agent => (
                <PermissionGuard permission={ACCESS.agents.manage}>
                    <Button
                        size="small"
                        startIcon={<RestoreIcon />}
                        disabled={restore.isPending}
                        onClick={() => restore.mutate(agent.id)}
                    >
                        Restore
                    </Button>
                </PermissionGuard>
            )}
        />
    )
}

export default DeletedAgentsWorkspace
