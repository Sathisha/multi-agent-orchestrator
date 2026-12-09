import React, { useState } from 'react'
import { Alert, Box, Button, Card, CardContent, Chip, FormControlLabel, Switch, TextField, Typography } from '@mui/material'
import { accessProblems, parseHosts, SecretChanges, secretNameProblem } from '../../utils/toolAccess'

export interface AccessDraft {
    requiresApproval: boolean
    networkAccess: boolean
    hostsText: string
    secretChanges: SecretChanges
}

export const draftFromTool = (
    tool: { requires_approval?: boolean; network_access?: boolean; allowed_hosts?: string[] },
): AccessDraft => ({
    requiresApproval: !!tool.requires_approval,
    networkAccess: !!tool.network_access,
    hostsText: (tool.allowed_hosts || []).join('\n'),
    secretChanges: {},
})

/** Fields for the update request, or problems that block saving. */
export const accessRequest = (draft: AccessDraft) => {
    const hosts = parseHosts(draft.hostsText)
    return {
        problems: accessProblems(draft.networkAccess, hosts),
        fields: {
            requires_approval: draft.requiresApproval,
            network_access: draft.networkAccess,
            allowed_hosts: hosts,
            ...(Object.keys(draft.secretChanges).length ? { secrets: draft.secretChanges } : {}),
        },
    }
}

interface Props {
    tool: { requires_approval?: boolean; network_access?: boolean; allowed_hosts?: string[]; secret_names?: string[] }
    editing: boolean
    draft: AccessDraft
    onChange: (draft: AccessDraft) => void
}

const approvalText = (on: boolean) =>
    on ? 'Yes: each call an agent makes waits for approval' : 'No: agents call it directly'

const label = { color: '#969696' }
const text = { color: '#cccccc' }

/**
 * Whether calls need a person's approval, and the network access, allowed hosts and
 * secrets of a custom tool (see docs/CUSTOM_TOOL_SANDBOX.md and docs/CONFIGURATION.md).
 */
const ToolAccessSettings: React.FC<Props> = ({ tool, editing, draft, onChange }) => {
    const [newName, setNewName] = useState('')
    const [newValue, setNewValue] = useState('')

    const stored = (tool.secret_names || []).filter((n) => draft.secretChanges[n] !== null)
    const added = Object.keys(draft.secretChanges).filter((n) => draft.secretChanges[n] !== null && !stored.includes(n))
    const nameProblem = newName ? secretNameProblem(newName) : null
    const { problems } = accessRequest(draft)

    const setSecret = (name: string, value: string | null) => {
        const changes = { ...draft.secretChanges }
        if (value === null && !(tool.secret_names || []).includes(name)) delete changes[name]
        else changes[name] = value
        onChange({ ...draft, secretChanges: changes })
    }

    return (
        <Card sx={{ backgroundColor: '#252526', border: '1px solid #2d2d30', mb: 2 }}>
            <CardContent>
                <Typography variant="h6" sx={{ ...text, mb: 2 }}>
                    Approval, network and secrets
                </Typography>
                <Box sx={{ display: 'grid', gridTemplateColumns: '200px 1fr', gap: 2, alignItems: 'start' }}>
                    <Typography sx={label}>Needs approval:</Typography>
                    {editing ? (
                        <FormControlLabel
                            sx={text}
                            control={
                                <Switch
                                    checked={draft.requiresApproval}
                                    onChange={(e) => onChange({ ...draft, requiresApproval: e.target.checked })}
                                    inputProps={{ 'aria-label': 'Needs approval' }}
                                />
                            }
                            label={approvalText(draft.requiresApproval)}
                        />
                    ) : (
                        <Typography sx={text}>{approvalText(!!tool.requires_approval)}</Typography>
                    )}

                    <Typography sx={label}>Network access:</Typography>
                    {editing ? (
                        <FormControlLabel
                            sx={text}
                            control={
                                <Switch
                                    checked={draft.networkAccess}
                                    onChange={(e) => onChange({ ...draft, networkAccess: e.target.checked })}
                                />
                            }
                            label={draft.networkAccess ? 'On' : 'Off (no network)'}
                        />
                    ) : (
                        <Typography sx={text}>{tool.network_access ? 'On' : 'Off (no network)'}</Typography>
                    )}

                    <Typography sx={label}>Allowed hosts:</Typography>
                    {editing ? (
                        <TextField
                            fullWidth
                            size="small"
                            multiline
                            minRows={2}
                            disabled={!draft.networkAccess}
                            placeholder={'api.example.com\n*.wikipedia.org'}
                            value={draft.hostsText}
                            onChange={(e) => onChange({ ...draft, hostsText: e.target.value })}
                            helperText="One per line. *.example.com for subdomains, host:port for other ports, * for any public host. Private addresses are always blocked."
                        />
                    ) : (
                        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
                            {tool.network_access && (tool.allowed_hosts || []).length ? (
                                (tool.allowed_hosts || []).map((h) => <Chip key={h} size="small" label={h} />)
                            ) : (
                                <Typography sx={text}>None</Typography>
                            )}
                        </Box>
                    )}

                    <Typography sx={label}>Secrets:</Typography>
                    <Box>
                        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mb: editing ? 1 : 0 }}>
                            {[...stored, ...added].map((name) => (
                                <Chip
                                    key={name}
                                    size="small"
                                    label={added.includes(name) || draft.secretChanges[name] ? `${name} (unsaved)` : name}
                                    onDelete={editing ? () => setSecret(name, null) : undefined}
                                />
                            ))}
                            {!stored.length && !added.length && <Typography sx={text}>None</Typography>}
                        </Box>
                        {editing && (
                            <Box sx={{ display: 'flex', gap: 1, alignItems: 'flex-start' }}>
                                <TextField
                                    size="small"
                                    label="Name"
                                    placeholder="API_KEY"
                                    value={newName}
                                    error={!!nameProblem}
                                    helperText={nameProblem || ' '}
                                    onChange={(e) => setNewName(e.target.value)}
                                />
                                <TextField
                                    size="small"
                                    label="Value"
                                    type="password"
                                    autoComplete="new-password"
                                    value={newValue}
                                    helperText="Write-only. The tool reads context['secrets'][name]."
                                    onChange={(e) => setNewValue(e.target.value)}
                                />
                                <Button
                                    variant="outlined"
                                    disabled={!newName || !newValue || !!nameProblem}
                                    onClick={() => {
                                        setSecret(newName, newValue)
                                        setNewName('')
                                        setNewValue('')
                                    }}
                                >
                                    {stored.includes(newName) ? 'Replace' : 'Add'}
                                </Button>
                            </Box>
                        )}
                    </Box>
                </Box>
                {editing && problems.length > 0 && (
                    <Alert severity="warning" sx={{ mt: 2 }}>
                        {problems.join('. ')}
                    </Alert>
                )}
            </CardContent>
        </Card>
    )
}

export default ToolAccessSettings
