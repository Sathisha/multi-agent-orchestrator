import React from 'react'
import { Chip } from '@mui/material'
import type { MCPServerStatus } from '../../api/mcp'

const LABELS: Record<MCPServerStatus, { label: string; color: 'success' | 'error' | 'warning' | 'default' }> = {
    connected: { label: 'Connected', color: 'success' },
    disconnected: { label: 'Not connected', color: 'default' },
    error: { label: 'Error', color: 'error' },
    maintenance: { label: 'Maintenance', color: 'default' },
    authorization_required: { label: 'Needs authorization', color: 'warning' },
}

export default function MCPStatusChip({ status }: { status: MCPServerStatus }) {
    const { label, color } = LABELS[status] ?? { label: status, color: 'default' }
    return <Chip label={label} color={color} size="small" variant="outlined" />
}
