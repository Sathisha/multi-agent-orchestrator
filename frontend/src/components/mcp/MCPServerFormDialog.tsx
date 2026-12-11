/**
 * Add or edit an MCP server: transport, URL or command, authentication
 * (none, OAuth, bearer, API key, basic) and environment variables for stdio.
 */
import React, { useEffect, useState } from 'react'
import {
    Alert,
    Box,
    Button,
    Dialog,
    DialogActions,
    DialogContent,
    DialogTitle,
    IconButton,
    MenuItem,
    Stack,
    TextField,
    Typography,
} from '@mui/material'
import { Add, Delete } from '@mui/icons-material'
import { useQuery } from '@tanstack/react-query'
import type { MCPServer } from '../../api/mcp'
import { mcpBridgeApi } from '../../api/mcpBridge'
import { errorMessage, useCreateMCPServer, useUpdateMCPServer } from '../../hooks/useMCPServers'
import {
    AUTH_TYPES,
    TRANSPORTS,
    emptyForm,
    formFromServer,
    isHttpTransport,
    requestFromForm,
    validateForm,
    type MCPServerFormValues,
    type SecretField,
} from '../../utils/mcpServerForm'

interface Props {
    open: boolean
    onClose: () => void
    /** Edit this server; without it the dialog adds one. */
    server?: MCPServer
    onSaved?: (server: MCPServer) => void
}

export default function MCPServerFormDialog({ open, onClose, server, onSaved }: Props) {
    const [values, setValues] = useState<MCPServerFormValues>(emptyForm)
    const [formError, setFormError] = useState<string | null>(null)
    const create = useCreateMCPServer()
    const update = useUpdateMCPServer(server?.id ?? '')
    const saving = create.isPending || update.isPending
    const saveError = create.error || update.error

    const bridge = useQuery({
        queryKey: ['mcp-bridge', 'servers'],
        queryFn: mcpBridgeApi.discoverServers,
        enabled: open && !server,
        retry: false,
        staleTime: 60_000,
    })
    const bridgeServers = bridge.data?.available ? bridge.data.servers : []

    useEffect(() => {
        if (!open) return
        setValues(server ? formFromServer(server) : emptyForm())
        setFormError(null)
        create.reset()
        update.reset()
        // eslint-disable-next-line react-hooks/exhaustive-deps -- reset only when the dialog opens
    }, [open, server?.id])

    const set = <K extends keyof MCPServerFormValues>(key: K, value: MCPServerFormValues[K]) =>
        setValues(v => ({ ...v, [key]: value }))

    const secretProps = (field: SecretField, label: string) => ({
        label,
        type: 'password',
        fullWidth: true,
        autoComplete: 'new-password',
        value: values[field],
        onChange: (e: React.ChangeEvent<HTMLInputElement>) => set(field, e.target.value),
        placeholder: values.saved.includes(field) ? 'Saved. Leave empty to keep it.' : undefined,
        InputLabelProps: values.saved.includes(field) ? { shrink: true } : undefined,
    })

    const applyBridge = (name: string) => {
        const preset = bridgeServers.find(s => s.name === name)
        if (!preset) return
        setValues(v => ({
            ...v,
            name: preset.display_name || preset.name,
            transport: 'websocket',
            target: preset.websocket_url,
            authType: 'none',
        }))
    }

    const submit = async () => {
        const problem = validateForm(values)
        setFormError(problem)
        if (problem) return
        const body = requestFromForm(values)
        const saved = server ? await update.mutateAsync(body) : await create.mutateAsync(body)
        onSaved?.(saved)
        onClose()
    }

    const transportHelp = TRANSPORTS.find(t => t.value === values.transport)?.help
    const authTypes = AUTH_TYPES.filter(a => a.value !== 'oauth' || isHttpTransport(values.transport))

    return (
        <Dialog open={open} onClose={saving ? undefined : onClose} maxWidth="sm" fullWidth>
            <DialogTitle>{server ? `Edit ${server.name}` : 'Add MCP server'}</DialogTitle>
            <DialogContent dividers>
                <Stack spacing={2}>
                    {!server && bridgeServers.length > 0 && (
                        <TextField select label="Start from a bundled server (optional)" value=""
                                   onChange={e => applyBridge(e.target.value)} fullWidth
                                   helperText="Servers the mcp-bridge container runs">
                            {bridgeServers.map(s => (
                                <MenuItem key={s.name} value={s.name}>{s.display_name || s.name}</MenuItem>
                            ))}
                        </TextField>
                    )}

                    <TextField label="Name" value={values.name} onChange={e => set('name', e.target.value)}
                               required fullWidth autoFocus
                               helperText="Tools appear to agents as <name>_<tool>" />
                    <TextField label="Description" value={values.description}
                               onChange={e => set('description', e.target.value)} fullWidth />

                    <TextField select label="Transport" value={values.transport} fullWidth helperText={transportHelp}
                               onChange={e => {
                                   const transport = e.target.value as MCPServerFormValues['transport']
                                   setValues(v => ({
                                       ...v,
                                       transport,
                                       authType: v.authType === 'oauth' && !isHttpTransport(transport) ? 'none' : v.authType,
                                   }))
                               }}>
                        {TRANSPORTS.map(t => <MenuItem key={t.value} value={t.value}>{t.label}</MenuItem>)}
                    </TextField>

                    <TextField
                        label={values.transport === 'stdio' ? 'Command' : 'URL'}
                        value={values.target}
                        onChange={e => set('target', e.target.value)}
                        required
                        fullWidth
                        placeholder={values.transport === 'stdio' ? 'npx -y @modelcontextprotocol/server-everything'
                            : values.transport === 'websocket' ? 'ws://mcp-bridge:8000/mcp/<name>'
                                : 'https://mcp.example.com/mcp'}
                    />

                    {values.transport !== 'stdio' && (
                        <>
                            <TextField select label="Authentication" value={values.authType} fullWidth
                                       onChange={e => set('authType', e.target.value as MCPServerFormValues['authType'])}>
                                {authTypes.map(a => <MenuItem key={a.value} value={a.value}>{a.label}</MenuItem>)}
                            </TextField>

                            {values.authType === 'bearer' && <TextField {...secretProps('token', 'Token')} />}
                            {values.authType === 'api_key' && (
                                <Stack direction="row" spacing={2}>
                                    <TextField label="Header" value={values.apiKeyHeader}
                                               onChange={e => set('apiKeyHeader', e.target.value)} sx={{ width: '40%' }} />
                                    <TextField {...secretProps('apiKey', 'API key')} />
                                </Stack>
                            )}
                            {values.authType === 'basic' && (
                                <Stack direction="row" spacing={2}>
                                    <TextField label="Username" value={values.username} fullWidth
                                               onChange={e => set('username', e.target.value)} />
                                    <TextField {...secretProps('password', 'Password')} />
                                </Stack>
                            )}
                            {values.authType === 'oauth' && (
                                <Box>
                                    <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                                        After saving, choose Authorize on the server&apos;s page to sign in. The client is
                                        registered automatically when the authorization server allows it; otherwise
                                        register one there and enter its ID here.
                                    </Typography>
                                    <Stack spacing={2}>
                                        <TextField label="Client ID (optional)" value={values.oauthClientId} fullWidth
                                                   onChange={e => set('oauthClientId', e.target.value)} />
                                        {values.oauthClientId.trim() && (
                                            <TextField {...secretProps('oauthClientSecret', 'Client secret (optional)')} />
                                        )}
                                        <TextField label="Extra scopes (optional)" value={values.oauthScope} fullWidth
                                                   onChange={e => set('oauthScope', e.target.value)}
                                                   helperText="Space-separated, requested on top of what the server asks for" />
                                    </Stack>
                                </Box>
                            )}
                        </>
                    )}

                    {values.transport === 'stdio' && (
                        <Box>
                            <Typography variant="subtitle2" gutterBottom>Environment variables</Typography>
                            <Stack spacing={1}>
                                {values.env.map((row, index) => (
                                    <Stack direction="row" spacing={1} key={index}>
                                        <TextField size="small" label="Name" value={row.key} sx={{ width: '40%' }}
                                                   onChange={e => set('env', values.env.map((r, i) => i === index ? { ...r, key: e.target.value } : r))} />
                                        <TextField size="small" label="Value" type="password" fullWidth value={row.value}
                                                   placeholder={row.saved ? 'Saved. Leave empty to keep it.' : undefined}
                                                   InputLabelProps={row.saved ? { shrink: true } : undefined}
                                                   onChange={e => set('env', values.env.map((r, i) => i === index ? { ...r, value: e.target.value } : r))} />
                                        <IconButton aria-label="Remove variable"
                                                    onClick={() => set('env', values.env.filter((_, i) => i !== index))}>
                                            <Delete fontSize="small" />
                                        </IconButton>
                                    </Stack>
                                ))}
                                <Box>
                                    <Button size="small" startIcon={<Add />}
                                            onClick={() => set('env', [...values.env, { key: '', value: '' }])}>
                                        Add variable
                                    </Button>
                                </Box>
                            </Stack>
                        </Box>
                    )}

                    {(formError || saveError) && (
                        <Alert severity="error">{formError || errorMessage(saveError, 'Could not save the server')}</Alert>
                    )}
                </Stack>
            </DialogContent>
            <DialogActions>
                <Button onClick={onClose} disabled={saving}>Cancel</Button>
                <Button variant="contained" onClick={() => submit().catch(() => undefined)} disabled={saving}>
                    {saving ? 'Saving…' : server ? 'Save' : 'Add server'}
                </Button>
            </DialogActions>
        </Dialog>
    )
}
