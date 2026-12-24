import React, { useState, useEffect } from 'react'
import {
    Box,
    Typography,
    TextField,
    Select,
    MenuItem,
    FormControl,
    InputLabel,
    Button,
    Accordion,
    AccordionSummary,
    AccordionDetails,
    IconButton,
    Chip
} from '@mui/material'
import {
    Close as CloseIcon,
    ExpandMore as ExpandMoreIcon,
    Settings as SettingsIcon
} from '@mui/icons-material'
import { Node } from 'reactflow'
import { Agent } from '../../api/agents'
import type { StepInputField } from '../../utils/stepInput'
import InputFieldsEditor, { tidyFields } from './InputFieldsEditor'

interface NodeConfigPanelProps {
    node: Node | null
    agents: Agent[]
    onClose: () => void
    onSave: (nodeId: string, updates: Partial<Node>) => void
}

const inRange = (value: string, min: number, max: number) =>
    value.trim() !== '' && Number(value) >= min && Number(value) <= max

const NodeConfigPanel: React.FC<NodeConfigPanelProps> = ({ node, agents, onClose, onSave }) => {
    const [label, setLabel] = useState('')
    const [selectedAgentId, setSelectedAgentId] = useState<string>('')
    const [timeout, setTimeout] = useState('')
    const [retryAttempts, setRetryAttempts] = useState('0')
    const [retryDelay, setRetryDelay] = useState('1')
    const [description, setDescription] = useState('')
    const [instructions, setInstructions] = useState('')
    const [onReject, setOnReject] = useState<'stop' | 'continue'>('stop')
    const [timeoutHours, setTimeoutHours] = useState('')
    const [fields, setFields] = useState<StepInputField[]>([])

    useEffect(() => {
        if (node) {
            setLabel(node.data.label || '')
            setSelectedAgentId(node.data.agentId || '')

            // Load from config
            const config = node.data.config || {}
            setTimeout(config.timeout ? String(config.timeout) : '')
            setRetryAttempts(String(config.retryAttempts ?? 0))
            setRetryDelay(String(config.retryDelay ?? 1))
            setDescription(config.description || '')
            setInstructions(config.instructions || '')
            setOnReject(config.on_reject === 'continue' ? 'continue' : 'stop')
            setFields(Array.isArray(config.fields) ? config.fields : [])
            setTimeoutHours(config.timeout_hours == null ? '' : String(config.timeout_hours))
        }
    }, [node])

    if (!node) {
        return null
    }

    const isInputNode = node.data.nodeType === 'input'
    // Both wait for a person and share these settings
    const isPersonNode = node.data.nodeType === 'approval' || isInputNode
    const isAgentNode = node.data.nodeType === 'agent'

    // Same limits as backend/shared/services/step_limits.py
    const retries = Number(retryAttempts)
    const timeoutInvalid = timeout.trim() !== '' && !inRange(timeout, 1, 300)
    const retriesInvalid = !inRange(retryAttempts, 0, 5) || !Number.isInteger(retries)
    const delayInvalid = retries > 0 && !inRange(retryDelay, 0, 60)
    const cannotSave = isAgentNode && (!selectedAgentId || timeoutInvalid || retriesInvalid || delayInvalid)

    const applyChanges = () => {
        const selectedAgent = agents.find(a => a.id === selectedAgentId)
        const hours = timeoutHours.trim()
        // Only the config of a step is stored, so the description lives there
        const descriptionConfig = description || node.data.config?.description ? { description } : {}

        onSave(node.id, {
            data: {
                ...node.data,
                label,
                ...(isPersonNode ? {
                    config: {
                        ...node.data.config,
                        ...descriptionConfig,
                        instructions: instructions.trim(),
                        on_reject: onReject,
                        // Empty means the server's default
                        timeout_hours: hours === '' ? undefined : Number(hours),
                        ...(isInputNode ? { fields: tidyFields(fields) } : {}),
                    }
                } : {
                    agentId: selectedAgentId || undefined,
                    agentName: selectedAgent?.name || node.data.agentName,
                    config: {
                        ...node.data.config,
                        ...descriptionConfig,
                        // Only agent steps have a time limit and retries
                        ...(isAgentNode ? {
                            // Empty means no limit of its own
                            timeout: timeout.trim() === '' ? undefined : Number(timeout),
                            retryAttempts: retries,
                            retryDelay: retries > 0 ? Number(retryDelay) : undefined,
                        } : {}),
                    }
                })
            }
        })
    }

    const handleSave = () => {
        applyChanges()
        onClose()
    }

    // Doesn't close the panel, so editing can continue
    const handleApply = applyChanges

    const nodeTypeLabel = node.data.nodeType || 'Unknown'

    return (
        <Box
            sx={{
                width: 350,
                height: '100%',
                borderLeft: '1px solid',
                borderColor: 'divider',
                backgroundColor: 'background.paper',
                display: 'flex',
                flexDirection: 'column',
                overflow: 'hidden'
            }}
        >
            {/* Header */}
            <Box
                sx={{
                    p: 2,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    borderBottom: '1px solid',
                    borderColor: 'divider',
                    backgroundColor: 'background.paper'
                }}
            >
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                    <SettingsIcon color="primary" />
                    <Typography variant="h6" fontWeight="bold">
                        Node Configuration
                    </Typography>
                </Box>
                <IconButton size="small" onClick={onClose}>
                    <CloseIcon />
                </IconButton>
            </Box>

            {/* Content */}
            <Box sx={{ flex: 1, overflow: 'auto', p: 2 }}>
                {/* General Settings */}
                <Box sx={{ mb: 3 }}>
                    <Typography variant="subtitle2" fontWeight="bold" gutterBottom>
                        General
                    </Typography>

                    <TextField
                        label="Label"
                        fullWidth
                        size="small"
                        value={label}
                        onChange={(e) => setLabel(e.target.value)}
                        sx={{ mb: 2 }}
                    />

                    <Box sx={{ mb: 2 }}>
                        <Typography variant="caption" color="text.secondary" gutterBottom>
                            Node Type
                        </Typography>
                        <Box sx={{ mt: 0.5 }}>
                            <Chip
                                label={nodeTypeLabel}
                                size="small"
                                sx={{
                                    backgroundColor: '#e3f2fd',
                                    color: '#007acc',
                                    textTransform: 'capitalize'
                                }}
                            />
                        </Box>
                    </Box>

                    {isAgentNode && (
                        <FormControl fullWidth size="small" sx={{ mb: 2 }}>
                            <InputLabel>Agent</InputLabel>
                            <Select
                                value={selectedAgentId}
                                label="Agent"
                                onChange={(e) => setSelectedAgentId(e.target.value)}
                            >
                                <MenuItem value="">
                                    <em>Select an agent...</em>
                                </MenuItem>
                                {agents.map((agent) => (
                                    <MenuItem key={agent.id} value={agent.id}>
                                        {agent.name}
                                    </MenuItem>
                                ))}
                            </Select>
                        </FormControl>
                    )}

                    {isPersonNode && (
                        <>
                            {isInputNode && <InputFieldsEditor fields={fields} onChange={setFields} />}
                            <TextField
                                label={isInputNode ? 'Instructions for the person' : 'Instructions for the reviewer'}
                                fullWidth
                                multiline
                                rows={3}
                                size="small"
                                value={instructions}
                                onChange={(e) => setInstructions(e.target.value)}
                                placeholder={isInputNode ? 'What do you need from them?' : 'What should the reviewer check?'}
                                sx={{ mb: 2 }}
                            />
                            <TextField
                                select
                                label={isInputNode ? 'If declined or expired' : 'If rejected or expired'}
                                fullWidth
                                size="small"
                                value={onReject}
                                onChange={(e) => setOnReject(e.target.value as 'stop' | 'continue')}
                                helperText={onReject === 'continue'
                                    ? 'Route on the edge field approval.decision (approved, rejected, expired). Edges without a condition are always followed.'
                                    : 'The run ends as cancelled.'}
                                sx={{ mb: 2 }}
                            >
                                <MenuItem value="stop">Stop the workflow</MenuItem>
                                <MenuItem value="continue">Continue with the decision</MenuItem>
                            </TextField>
                            <TextField
                                label="Expires after (hours)"
                                type="number"
                                fullWidth
                                size="small"
                                value={timeoutHours}
                                onChange={(e) => setTimeoutHours(e.target.value)}
                                inputProps={{ min: 0, max: 8760 }}
                                helperText="Empty uses the server default, 0 waits forever"
                                sx={{ mb: 2 }}
                            />
                        </>
                    )}

                    <TextField
                        label="Description (Optional)"
                        fullWidth
                        multiline
                        rows={2}
                        size="small"
                        value={description}
                        onChange={(e) => setDescription(e.target.value)}
                        placeholder="Add a description for this node..."
                    />
                </Box>

                {/* Advanced Settings */}
                {isAgentNode && <Accordion defaultExpanded={false} elevation={0}>
                    <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                        <Typography variant="subtitle2" fontWeight="bold">
                            Advanced Settings
                        </Typography>
                    </AccordionSummary>
                    <AccordionDetails>
                        <Box>
                            <TextField
                                label="Timeout (seconds)"
                                type="number"
                                fullWidth
                                size="small"
                                value={timeout}
                                onChange={(e) => setTimeout(e.target.value)}
                                error={timeoutInvalid}
                                inputProps={{ min: 1, max: 300 }}
                                sx={{ mb: 2 }}
                                helperText="For each attempt, 1 to 300. Empty means no limit besides the run's own (300)"
                            />

                            <TextField
                                label="Retry Attempts"
                                type="number"
                                fullWidth
                                size="small"
                                value={retryAttempts}
                                onChange={(e) => setRetryAttempts(e.target.value)}
                                error={retriesInvalid}
                                inputProps={{ min: 0, max: 5 }}
                                sx={{ mb: 2 }}
                                helperText="How often to try again after a failure or timeout, 0 to 5. Tool calls that already ran are not repeated"
                            />

                            {retries > 0 && (
                                <TextField
                                    label="Retry Delay (seconds)"
                                    type="number"
                                    fullWidth
                                    size="small"
                                    value={retryDelay}
                                    onChange={(e) => setRetryDelay(e.target.value)}
                                    error={delayInvalid}
                                    inputProps={{ min: 0, max: 60 }}
                                    helperText="Wait before each retry, 0 to 60"
                                />
                            )}
                        </Box>
                    </AccordionDetails>
                </Accordion>}
            </Box>

            {/* Footer Actions */}
            <Box
                sx={{
                    p: 2,
                    borderTop: '1px solid',
                    borderColor: 'divider',
                    backgroundColor: 'background.paper',
                    display: 'flex',
                    gap: 1,
                    justifyContent: 'flex-end'
                }}
            >
                <Button variant="outlined" onClick={onClose}>
                    Cancel
                </Button>
                <Button
                    variant="outlined"
                    onClick={handleApply}
                    disabled={cannotSave}
                >
                    Apply
                </Button>
                <Button
                    variant="contained"
                    onClick={handleSave}
                    disabled={cannotSave}
                >
                    Save & Close
                </Button>
            </Box>
        </Box>
    )
}

export default NodeConfigPanel
