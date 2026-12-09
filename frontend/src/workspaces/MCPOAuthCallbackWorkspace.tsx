/**
 * Where an MCP server's authorization server sends the browser back
 * (MCP_OAUTH_REDIRECT_URL). Posts the query to the backend, which checks the
 * state and issuer and exchanges the code, then opens the server's page.
 */
import React, { useEffect, useRef } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Alert, Box, Button, CircularProgress, Stack, Typography } from '@mui/material'
import { OAUTH_RETURN_KEY, errorMessage, useCompleteMCPAuthorization } from '../hooks/useMCPServers'

const MCPOAuthCallbackWorkspace: React.FC = () => {
    const [params] = useSearchParams()
    const navigate = useNavigate()
    const complete = useCompleteMCPAuthorization()
    const sent = useRef(false)
    const state = params.get('state')

    useEffect(() => {
        // The state is single use: post it once, also under StrictMode's double effects.
        if (sent.current || !state) return
        sent.current = true
        complete.mutate(
            {
                state,
                code: params.get('code'),
                iss: params.get('iss'),
                error: params.get('error'),
                error_description: params.get('error_description'),
            },
            {
                onSuccess: server => {
                    sessionStorage.removeItem(OAUTH_RETURN_KEY)
                    navigate(`/mcp/${server.id}`, { replace: true })
                },
            },
        )
    }, [state, params, complete, navigate])

    const returnTo = sessionStorage.getItem(OAUTH_RETURN_KEY)

    if (!state) {
        return (
            <Box sx={{ p: 3 }}>
                <Alert severity="error">This page needs the response from an authorization server.</Alert>
            </Box>
        )
    }

    if (complete.isError) {
        return (
            <Box sx={{ p: 3 }}>
                <Stack spacing={2} sx={{ maxWidth: 640 }}>
                    <Typography variant="h5">Authorization failed</Typography>
                    <Alert severity="error">{errorMessage(complete.error)}</Alert>
                    <Box>
                        <Button variant="contained" onClick={() => navigate(returnTo ? `/mcp/${returnTo}` : '/mcp', { replace: true })}>
                            Back to the server
                        </Button>
                    </Box>
                </Stack>
            </Box>
        )
    }

    return (
        <Box sx={{ p: 3, display: 'flex', alignItems: 'center', gap: 2 }}>
            <CircularProgress size={24} />
            <Typography>Finishing authorization and connecting to the server…</Typography>
        </Box>
    )
}

export default MCPOAuthCallbackWorkspace
