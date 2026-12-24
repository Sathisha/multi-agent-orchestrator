import React from 'react'
import { Button, Tooltip } from '@mui/material'
import { RestoreFromTrash as RestoreIcon } from '@mui/icons-material'
import type { DeletedChain } from '../../api/chains'
import { ACCESS } from '../../auth/permissions'
import { usePermissions } from '../../hooks/usePermissions'

interface RestoreChainButtonProps {
    chain: DeletedChain
    disabled: boolean
    onRestore: () => void
}

/** Restores a workflow. Its deleted agents come with it, which takes the right to manage agents. */
const RestoreChainButton: React.FC<RestoreChainButtonProps> = ({ chain, disabled, onRestore }) => {
    const { hasPermission } = usePermissions()
    if (!hasPermission(ACCESS.workflows.manage)) return null
    const blocked = chain.deleted_agents.length > 0 && !hasPermission(ACCESS.agents.manage)

    return (
        <Tooltip title={blocked ? 'It uses deleted agents. Someone who can manage agents has to restore them first.' : ''}>
            <span>
                <Button size="small" startIcon={<RestoreIcon />} disabled={disabled || blocked} onClick={onRestore}>
                    Restore
                </Button>
            </span>
        </Tooltip>
    )
}

export default RestoreChainButton
