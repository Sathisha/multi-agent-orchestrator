/**
 * OAuth state of one MCP server, with Authorize / Disconnect.
 *
 * Authorize sends the browser to the server's authorization server, which
 * sends it back to /mcp/oauth/callback (MCPOAuthCallbackWorkspace).
 */
import React from 'react'
import { Alert, Box, Button, Chip, Paper, Stack, Typography } from '@mui/material'
import { Key, LinkOff } from '@mui/icons-material'
import type { MCPServer } from '../../api/mcp'
import { errorMessage, useRevokeMCPAuthorization, useStartMCPAuthorization } from '../../hooks/useMCPServers'

const REGISTRATION: Record<string, string> = {
    'pre-registered': 'Pre-registered client',
    'client-id-metadata': 'Client ID Metadata Document',
    dynamic: 'Dynamic client registration',
}

const formatTime = (value?: string | null) => (value ? new Date(value).toLocaleString() : null)

export default function MCPAuthorizationPanel({ server, canManage }: { server: MCPServer; canManage: boolean }) {
    const start = useStartMCPAuthorization()
    const revoke = useRevokeMCPAuthorization()
    const oauth = server.oauth
    const authorized = !!oauth?.authorized
    const expires = formatTime(oauth?.expires_at)
    const expired = !!oauth?.expires_at && new Date(oauth.expires_at) < new Date()

    return (
        <Paper sx={{ p: 2 }}>
            <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 1 }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 600 }}>OAuth</Typography>
                <Chip size="small" variant="outlined" color={authorized ? 'success' : 'warning'}
                      label={authorized ? 'Authorized' : 'Not authorized'} />
            </Stack>

            {authorized ? (
                <Box component="dl" sx={{ m: 0, display: 'grid', gridTemplateColumns: 'max-content 1fr', columnGap: 2, rowGap: 0.5 }}>
                    <Typography component="dt" variant="body2" color="text.secondary">Authorized</Typography>
                    <Typography component="dd" variant="body2" sx={{ m: 0 }}>{formatTime(oauth?.authorized_at) ?? 'Unknown'}</Typography>
                    {oauth?.issuer && <>
                        <Typography component="dt" variant="body2" color="text.secondary">Authorization server</Typography>
                        <Typography component="dd" variant="body2" sx={{ m: 0, wordBreak: 'break-all' }}>{oauth.issuer}</Typography>
                    </>}
                    {oauth?.scope && <>
                        <Typography component="dt" variant="body2" color="text.secondary">Scope</Typography>
                        <Typography component="dd" variant="body2" sx={{ m: 0 }}>{oauth.scope}</Typography>
                    </>}
                    <Typography component="dt" variant="body2" color="text.secondary">Access token</Typography>
                    <Typography component="dd" variant="body2" sx={{ m: 0 }}>
                        {expires ? `${expired ? 'expired' : 'expires'} ${expires}` : 'no expiry given'}
                        {oauth?.refreshable ? ', renewed automatically' : ''}
                    </Typography>
                    {oauth?.registration && <>
                        <Typography component="dt" variant="body2" color="text.secondary">Client</Typography>
                        <Typography component="dd" variant="body2" sx={{ m: 0 }}>{REGISTRATION[oauth.registration] ?? oauth.registration}</Typography>
                    </>}
                </Box>
            ) : (
                <Typography variant="body2" color="text.secondary">
                    This server uses OAuth. Someone with permission to manage MCP servers has to sign in to its
                    authorization server once; agents then use that grant, and tokens are renewed automatically.
                </Typography>
            )}

            {(start.error || revoke.error) && (
                <Alert severity="error" sx={{ mt: 2 }}>{errorMessage(start.error || revoke.error)}</Alert>
            )}

            {canManage && (
                <Stack direction="row" spacing={1} sx={{ mt: 2 }}>
                    <Button variant={authorized ? 'outlined' : 'contained'} startIcon={<Key />}
                            disabled={start.isPending} onClick={() => start.mutate(server.id)}>
                        {start.isPending ? 'Opening sign-in…' : authorized ? 'Authorize again' : 'Authorize'}
                    </Button>
                    {authorized && (
                        <Button color="error" startIcon={<LinkOff />} disabled={revoke.isPending}
                                onClick={() => revoke.mutate(server.id)}>
                            Disconnect
                        </Button>
                    )}
                </Stack>
            )}
        </Paper>
    )
}
