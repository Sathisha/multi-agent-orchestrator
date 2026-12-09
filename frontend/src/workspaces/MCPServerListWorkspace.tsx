import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
    Alert,
    Box,
    Button,
    Card,
    CardActionArea,
    CardContent,
    Chip,
    CircularProgress,
    Grid,
    Stack,
    Typography,
} from '@mui/material'
import { Add, Key, Refresh } from '@mui/icons-material'
import type { MCPServer } from '../api/mcp'
import MCPServerFormDialog from '../components/mcp/MCPServerFormDialog'
import MCPStatusChip from '../components/mcp/MCPStatusChip'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'
import { errorMessage, useMCPServers } from '../hooks/useMCPServers'
import { TRANSPORTS } from '../utils/mcpServerForm'

const transportLabel = (protocol: string) =>
    TRANSPORTS.find(t => t.value === protocol)?.label ?? protocol

function ServerCard({ server }: { server: MCPServer }) {
    const navigate = useNavigate()
    const authType = (server.auth_config as Record<string, unknown> | undefined)?.type
    return (
        <Card sx={{ height: '100%' }}>
            <CardActionArea onClick={() => navigate(`/mcp/${server.id}`)} sx={{ height: '100%', alignItems: 'flex-start' }}>
                <CardContent>
                    <Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={1} sx={{ mb: 1 }}>
                        <Typography variant="h6" noWrap title={server.name}>{server.name}</Typography>
                        <MCPStatusChip status={server.status} />
                    </Stack>
                    <Typography variant="body2" color="text.secondary" noWrap title={server.base_url} sx={{ mb: 1.5 }}>
                        {server.base_url}
                    </Typography>
                    <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                        <Chip size="small" label={transportLabel(server.protocol)} />
                        {authType === 'oauth' && (
                            <Chip size="small" icon={<Key />} label={server.oauth?.authorized ? 'OAuth' : 'OAuth, not authorized'}
                                  color={server.oauth?.authorized ? 'default' : 'warning'} variant="outlined" />
                        )}
                        <Chip size="small" variant="outlined" label={`${server.tool_count ?? 0} tools`} />
                    </Stack>
                    {server.status === 'error' && server.last_error && (
                        <Typography variant="caption" color="error" sx={{ display: 'block', mt: 1 }} noWrap title={server.last_error}>
                            {server.last_error}
                        </Typography>
                    )}
                </CardContent>
            </CardActionArea>
        </Card>
    )
}

const MCPServerListWorkspace: React.FC = () => {
    const navigate = useNavigate()
    const { data: servers, isLoading, isFetching, error, refetch } = useMCPServers()
    const [adding, setAdding] = useState(false)

    return (
        <Box sx={{ height: '100%', overflowY: 'auto', p: 3 }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 3 }}>
                <Box>
                    <Typography variant="h4" sx={{ fontWeight: 600 }}>MCP Servers</Typography>
                    <Typography color="text.secondary">
                        Model Context Protocol servers whose tools agents can use.
                    </Typography>
                </Box>
                <Stack direction="row" spacing={1}>
                    <Button startIcon={<Refresh />} onClick={() => refetch()} disabled={isFetching}>Refresh</Button>
                    <PermissionGuard permission={ACCESS.mcp.manage}>
                        <Button variant="contained" startIcon={<Add />} onClick={() => setAdding(true)}>Add server</Button>
                    </PermissionGuard>
                </Stack>
            </Stack>

            {error && <Alert severity="error" sx={{ mb: 2 }}>{errorMessage(error, 'Could not load MCP servers')}</Alert>}

            {isLoading ? (
                <Box sx={{ display: 'flex', justifyContent: 'center', mt: 6 }}><CircularProgress /></Box>
            ) : servers && servers.length > 0 ? (
                <Grid container spacing={2}>
                    {servers.map(server => (
                        <Grid item xs={12} md={6} lg={4} key={server.id}>
                            <ServerCard server={server} />
                        </Grid>
                    ))}
                </Grid>
            ) : !error && (
                <Box sx={{ textAlign: 'center', mt: 8, color: 'text.secondary' }}>
                    <Typography variant="h6">No MCP servers yet</Typography>
                    <Typography>Add one to give agents its tools.</Typography>
                </Box>
            )}

            <MCPServerFormDialog open={adding} onClose={() => setAdding(false)}
                                 onSaved={server => navigate(`/mcp/${server.id}`)} />
        </Box>
    )
}

export default MCPServerListWorkspace
