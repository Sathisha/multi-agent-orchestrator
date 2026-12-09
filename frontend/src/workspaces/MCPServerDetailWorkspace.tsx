import React, { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import {
    Accordion,
    AccordionDetails,
    AccordionSummary,
    Alert,
    Box,
    Button,
    Chip,
    CircularProgress,
    Dialog,
    DialogActions,
    DialogContent,
    DialogContentText,
    DialogTitle,
    Grid,
    List,
    ListItemButton,
    ListItemIcon,
    ListItemText,
    Paper,
    Stack,
    Tab,
    Tabs,
    TextField,
    Typography,
} from '@mui/material'
import {
    ArrowBack, BugReport, ChatBubbleOutline, Construction, Delete, Description, Edit, ExpandMore, PlayArrow, Refresh,
} from '@mui/icons-material'
import { mcpApi, type MCPPrompt, type MCPResource } from '../api/mcp'
import MCPAuthorizationPanel from '../components/mcp/MCPAuthorizationPanel'
import MCPServerFormDialog from '../components/mcp/MCPServerFormDialog'
import MCPStatusChip from '../components/mcp/MCPStatusChip'
import { ACCESS } from '../auth/permissions'
import { usePermissions } from '../hooks/usePermissions'
import {
    errorMessage,
    useDeleteMCPServer,
    useMCPServer,
    useMCPServerTools,
    useRefreshMCPServer,
} from '../hooks/useMCPServers'
import { TRANSPORTS } from '../utils/mcpServerForm'

const pretty = (value: unknown) => (typeof value === 'string' ? value : JSON.stringify(value, null, 2))

function Field({ label, value }: { label: string; value: React.ReactNode }) {
    return (
        <>
            <Typography component="dt" variant="body2" color="text.secondary">{label}</Typography>
            <Typography component="dd" variant="body2" sx={{ m: 0, wordBreak: 'break-all' }}>{value}</Typography>
        </>
    )
}

const MCPServerDetailWorkspace: React.FC = () => {
    const { serverId } = useParams<{ serverId: string }>()
    const navigate = useNavigate()
    const { hasPermission } = usePermissions()
    const canManage = hasPermission(ACCESS.mcp.manage)

    const { data: server, isLoading, error } = useMCPServer(serverId)
    const connected = server?.status === 'connected'
    const { data: tools = [] } = useMCPServerTools(serverId)
    const refresh = useRefreshMCPServer()
    const remove = useDeleteMCPServer()

    const [tab, setTab] = useState(0)
    const [editing, setEditing] = useState(false)
    const [confirmDelete, setConfirmDelete] = useState(false)

    // Test lab
    const [selectedToolId, setSelectedToolId] = useState('')
    const [testInput, setTestInput] = useState('{}')
    const runTool = useMutation({
        mutationFn: ({ toolId, args }: { toolId: string; args: Record<string, unknown> }) => mcpApi.executeTool(toolId, args),
    })
    const [inputError, setInputError] = useState<string | null>(null)

    // Resources and prompts
    const [resource, setResource] = useState<MCPResource | null>(null)
    const readResource = useMutation({ mutationFn: (uri: string) => mcpApi.readResource(serverId as string, uri) })
    const [prompt, setPrompt] = useState<MCPPrompt | null>(null)
    const [promptArgs, setPromptArgs] = useState<Record<string, string>>({})
    const getPrompt = useMutation({
        mutationFn: ({ name, args }: { name: string; args: Record<string, string> }) =>
            mcpApi.getPrompt(serverId as string, name, args),
    })

    if (isLoading) {
        return <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}><CircularProgress /></Box>
    }
    if (error || !server) {
        return <Box sx={{ p: 3 }}><Alert severity="error">{errorMessage(error, 'Server not found')}</Alert></Box>
    }

    const isOAuth = (server.auth_config as Record<string, unknown> | undefined)?.type === 'oauth'
    const resources = server.resources ?? []
    const prompts = server.prompts ?? []
    const selectedTool = tools.find(t => t.id === selectedToolId)

    const execute = () => {
        if (!selectedTool) return
        let args: Record<string, unknown>
        try {
            args = JSON.parse(testInput || '{}')
        } catch {
            setInputError('Arguments must be valid JSON.')
            return
        }
        setInputError(null)
        runTool.mutate({ toolId: selectedTool.id, args })
    }

    return (
        <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
            <Stack direction="row" alignItems="center" spacing={2} sx={{ p: 2, borderBottom: 1, borderColor: 'divider' }}>
                <Button startIcon={<ArrowBack />} onClick={() => navigate('/mcp')}>Back</Button>
                <Typography variant="h6">{server.name}</Typography>
                <MCPStatusChip status={server.status} />
                <Box sx={{ flexGrow: 1 }} />
                {canManage && (
                    <>
                        <Button startIcon={<Refresh />} disabled={refresh.isPending} onClick={() => refresh.mutate(server.id)}>
                            {refresh.isPending ? 'Connecting…' : 'Reconnect'}
                        </Button>
                        <Button startIcon={<Edit />} onClick={() => setEditing(true)}>Edit</Button>
                        <Button color="error" startIcon={<Delete />} onClick={() => setConfirmDelete(true)}>Delete</Button>
                    </>
                )}
            </Stack>

            <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ borderBottom: 1, borderColor: 'divider', px: 2 }}>
                <Tab label="Overview" />
                <Tab label={`Tools (${tools.length})`} />
                <Tab label={`Resources (${resources.length})`} disabled={!connected} />
                <Tab label={`Prompts (${prompts.length})`} disabled={!connected} />
                <Tab label="Test lab" disabled={!connected || !tools.length} />
            </Tabs>

            <Box sx={{ flexGrow: 1, overflowY: 'auto', p: 3 }}>
                {refresh.error && <Alert severity="error" sx={{ mb: 2 }}>{errorMessage(refresh.error)}</Alert>}

                {tab === 0 && (
                    <Grid container spacing={3}>
                        <Grid item xs={12} md={6}>
                            <Stack spacing={3}>
                                {server.status === 'error' && server.last_error && (
                                    <Alert severity="error">{server.last_error}</Alert>
                                )}
                                {server.status === 'authorization_required' && (
                                    <Alert severity="warning">
                                        {isOAuth ? 'Authorize this server to use its tools.' : server.last_error}
                                    </Alert>
                                )}
                                <Paper sx={{ p: 2 }}>
                                    <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1 }}>Connection</Typography>
                                    <Box component="dl" sx={{ m: 0, display: 'grid', gridTemplateColumns: 'max-content 1fr', columnGap: 2, rowGap: 0.5 }}>
                                        <Field label={server.protocol === 'stdio' ? 'Command' : 'URL'} value={server.base_url} />
                                        <Field label="Transport" value={TRANSPORTS.find(t => t.value === server.protocol)?.label ?? server.protocol} />
                                        <Field label="Authentication" value={String((server.auth_config as Record<string, unknown>)?.type ?? 'none')} />
                                        <Field label="Last connected" value={server.last_connected_at ? new Date(server.last_connected_at).toLocaleString() : 'Never'} />
                                        {server.server_info?.name && <Field label="Server" value={`${server.server_info.name} ${server.server_info.version ?? ''}`} />}
                                        {server.server_info?.protocol_version && <Field label="Protocol version" value={String(server.server_info.protocol_version)} />}
                                    </Box>
                                    {server.description && (
                                        <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>{server.description}</Typography>
                                    )}
                                </Paper>
                            </Stack>
                        </Grid>
                        <Grid item xs={12} md={6}>
                            <Stack spacing={3}>
                                {isOAuth && <MCPAuthorizationPanel server={server} canManage={canManage} />}
                                <Paper sx={{ p: 2 }}>
                                    <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1 }}>Capabilities</Typography>
                                    {server.capabilities?.length ? (
                                        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                                            {server.capabilities.map(c => <Chip key={c} label={c} size="small" />)}
                                        </Stack>
                                    ) : (
                                        <Typography variant="body2" color="text.secondary">Not discovered yet.</Typography>
                                    )}
                                    {server.server_info?.instructions && (
                                        <Typography variant="body2" sx={{ mt: 1.5, whiteSpace: 'pre-wrap' }}>
                                            {String(server.server_info.instructions)}
                                        </Typography>
                                    )}
                                </Paper>
                            </Stack>
                        </Grid>
                    </Grid>
                )}

                {tab === 1 && (tools.length === 0 ? (
                    <Typography color="text.secondary">No tools discovered. Reconnect to discover them.</Typography>
                ) : (
                    <Stack spacing={1}>
                        {tools.map(tool => (
                            <Accordion key={tool.id} variant="outlined" disableGutters>
                                <AccordionSummary expandIcon={<ExpandMore />}>
                                    <Stack direction="row" alignItems="center" spacing={2}>
                                        <Construction color="action" />
                                        <Typography sx={{ fontWeight: 600 }}>{tool.name}</Typography>
                                        <Typography variant="body2" color="text.secondary">{tool.description}</Typography>
                                    </Stack>
                                </AccordionSummary>
                                <AccordionDetails>
                                    <Typography variant="subtitle2" gutterBottom>Input schema</Typography>
                                    <Paper variant="outlined" sx={{ p: 1, bgcolor: 'background.default' }}>
                                        <pre style={{ margin: 0, fontSize: '0.8rem' }}>{pretty(tool.input_schema)}</pre>
                                    </Paper>
                                </AccordionDetails>
                            </Accordion>
                        ))}
                    </Stack>
                ))}

                {tab === 2 && (resources.length === 0 ? (
                    <Typography color="text.secondary">No resources.</Typography>
                ) : (
                    <List>
                        {resources.map(res => (
                            <ListItemButton key={res.uri} disabled={!canManage}
                                            onClick={() => { setResource(res); readResource.mutate(res.uri) }}>
                                <ListItemIcon><Description /></ListItemIcon>
                                <ListItemText primary={res.name}
                                              secondary={[res.uri, res.description, res.mime_type].filter(Boolean).join(' · ')} />
                            </ListItemButton>
                        ))}
                    </List>
                ))}

                {tab === 3 && (prompts.length === 0 ? (
                    <Typography color="text.secondary">No prompts.</Typography>
                ) : (
                    <List>
                        {prompts.map(p => (
                            <ListItemButton key={p.name} disabled={!canManage}
                                            onClick={() => { setPrompt(p); setPromptArgs({}); getPrompt.reset() }}>
                                <ListItemIcon><ChatBubbleOutline /></ListItemIcon>
                                <ListItemText primary={p.name} secondary={p.description} />
                            </ListItemButton>
                        ))}
                    </List>
                ))}

                {tab === 4 && (
                    <Grid container spacing={3}>
                        <Grid item xs={12} md={4}>
                            <Paper sx={{ p: 1 }}>
                                <List dense>
                                    {tools.map(tool => (
                                        <ListItemButton key={tool.id} selected={tool.id === selectedToolId}
                                                        onClick={() => { setSelectedToolId(tool.id); runTool.reset() }}>
                                            <ListItemIcon><BugReport /></ListItemIcon>
                                            <ListItemText primary={tool.name} />
                                        </ListItemButton>
                                    ))}
                                </List>
                            </Paper>
                        </Grid>
                        <Grid item xs={12} md={8}>
                            {selectedTool ? (
                                <Stack spacing={2}>
                                    <TextField label="Arguments (JSON)" multiline minRows={8} value={testInput}
                                               onChange={e => setTestInput(e.target.value)} error={!!inputError}
                                               helperText={inputError ?? 'Runs through the tool registry, like an agent would.'}
                                               inputProps={{ style: { fontFamily: 'monospace', fontSize: 12 } }} />
                                    {canManage && (
                                        <Box>
                                            <Button variant="contained" startIcon={<PlayArrow />} onClick={execute} disabled={runTool.isPending}>
                                                {runTool.isPending ? 'Running…' : 'Run tool'}
                                            </Button>
                                        </Box>
                                    )}
                                    {runTool.error && <Alert severity="error">{errorMessage(runTool.error)}</Alert>}
                                    {runTool.data !== undefined && (
                                        <Paper variant="outlined" sx={{ p: 2, bgcolor: 'background.default' }}>
                                            <pre style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{pretty(runTool.data)}</pre>
                                        </Paper>
                                    )}
                                </Stack>
                            ) : (
                                <Typography color="text.secondary">Pick a tool to try it.</Typography>
                            )}
                        </Grid>
                    </Grid>
                )}
            </Box>

            <MCPServerFormDialog open={editing} server={server} onClose={() => setEditing(false)} />

            <Dialog open={confirmDelete} onClose={() => setConfirmDelete(false)}>
                <DialogTitle>Delete {server.name}?</DialogTitle>
                <DialogContent>
                    <DialogContentText>
                        Its tools are removed from every agent that uses them. This can&apos;t be undone.
                    </DialogContentText>
                    {remove.error && <Alert severity="error" sx={{ mt: 2 }}>{errorMessage(remove.error)}</Alert>}
                </DialogContent>
                <DialogActions>
                    <Button onClick={() => setConfirmDelete(false)}>Cancel</Button>
                    <Button color="error" variant="contained" disabled={remove.isPending}
                            onClick={() => remove.mutate(server.id, { onSuccess: () => navigate('/mcp') })}>
                        Delete
                    </Button>
                </DialogActions>
            </Dialog>

            <Dialog open={!!resource} onClose={() => setResource(null)} maxWidth="md" fullWidth>
                <DialogTitle>
                    {resource?.name}
                    <Typography variant="body2" color="text.secondary">{resource?.uri}</Typography>
                </DialogTitle>
                <DialogContent dividers>
                    {readResource.isPending ? <CircularProgress /> : readResource.error ? (
                        <Alert severity="error">{errorMessage(readResource.error)}</Alert>
                    ) : (
                        <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'monospace' }}>
                            {(readResource.data?.contents ?? []).map((c: any) => c.text ?? `[${c.mimeType ?? 'binary'}]`).join('\n')}
                        </pre>
                    )}
                </DialogContent>
                <DialogActions><Button onClick={() => setResource(null)}>Close</Button></DialogActions>
            </Dialog>

            <Dialog open={!!prompt} onClose={() => setPrompt(null)} maxWidth="md" fullWidth>
                <DialogTitle>{prompt?.name}</DialogTitle>
                <DialogContent dividers>
                    {getPrompt.data ? (
                        <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'monospace' }}>
                            {(getPrompt.data.messages ?? []).map((m: any) => `${m.role}: ${m.content?.text ?? pretty(m.content)}`).join('\n\n')}
                        </pre>
                    ) : (
                        <Stack spacing={2}>
                            {prompt?.description && <Typography>{prompt.description}</Typography>}
                            {prompt?.arguments?.map(arg => (
                                <TextField key={arg.name} label={arg.name} required={arg.required} helperText={arg.description}
                                           value={promptArgs[arg.name] ?? ''}
                                           onChange={e => setPromptArgs({ ...promptArgs, [arg.name]: e.target.value })} />
                            ))}
                            {getPrompt.error && <Alert severity="error">{errorMessage(getPrompt.error)}</Alert>}
                        </Stack>
                    )}
                </DialogContent>
                <DialogActions>
                    <Button onClick={() => setPrompt(null)}>Close</Button>
                    {!getPrompt.data && prompt && (
                        <Button variant="contained" disabled={getPrompt.isPending}
                                onClick={() => getPrompt.mutate({ name: prompt.name, args: promptArgs })}>
                            Get prompt
                        </Button>
                    )}
                </DialogActions>
            </Dialog>
        </Box>
    )
}

export default MCPServerDetailWorkspace
