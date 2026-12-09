import React from 'react'
import { Box, Typography } from '@mui/material'
import { Lock as LockIcon } from '@mui/icons-material'

/** Shown in place of a page the current user's roles don't allow. */
const AccessDenied: React.FC = () => (
    <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: 1, color: '#cccccc', p: 4, textAlign: 'center' }}>
        <LockIcon sx={{ fontSize: 48, color: '#858585' }} />
        <Typography variant="h6">You don&apos;t have access to this page</Typography>
        <Typography variant="body2" sx={{ color: '#858585' }}>
            Your roles don&apos;t include the permission it needs. Ask an administrator if you need it.
        </Typography>
    </Box>
)

export default AccessDenied
