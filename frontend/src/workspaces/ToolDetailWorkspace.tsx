import React, { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
    Box,
    Typography,
    Button,
    Card,
    CardContent,
    TextField,
    CircularProgress,
    Chip,
    Paper,
    Alert,
    Tabs,
    Tab,
    IconButton
} from '@mui/material'
import {
    ArrowBack as ArrowBackIcon,
    Code as CodeIcon,
    Edit as EditIcon,
    Save as SaveIcon,
    Cancel as CancelIcon
} from '@mui/icons-material'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { getTool, updateTool, CreateToolRequest } from '../api/tools'
import ToolAccessSettings, { AccessDraft, accessRequest, draftFromTool } from '../components/tools/ToolAccessSettings'
import ToolTestPanel from '../components/tools/ToolTestPanel'
import { errorMessage } from '../utils/errors'
import { changedToolFields, formFromTool, NEW_TOOL, ToolForm, toolFormProblems } from '../utils/toolForm'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'

interface TabPanelProps {
    children?: React.ReactNode
    index: number
    value: number
}

const TabPanel: React.FC<TabPanelProps> = ({ children, value, index }) => {
    return (
        <div role="tabpanel" hidden={value !== index}>
            {value === index && <Box sx={{ py: 3 }}>{children}</Box>}
        </div>
    )
}

const ToolDetailWorkspace: React.FC = () => {
    const { toolId } = useParams<{ toolId: string }>()
    const navigate = useNavigate()
    const queryClient = useQueryClient()

    const [tabValue, setTabValue] = useState(0)
    const [isEditing, setIsEditing] = useState(false)
    const [form, setForm] = useState<ToolForm>(NEW_TOOL)
    const [accessDraft, setAccessDraft] = useState<AccessDraft>(draftFromTool({}))

    const { data: tool, isLoading, error: loadError } = useQuery({
        queryKey: ['tool', toolId],
        queryFn: () => getTool(toolId!),
        enabled: !!toolId,
    })

    const updateMutation = useMutation({
        mutationFn: (data: { id: string; tool_request: Partial<CreateToolRequest> }) =>
            updateTool(data.id, data.tool_request),
        onSuccess: (saved) => {
            queryClient.setQueryData(['tool', toolId], saved)
            queryClient.invalidateQueries({ queryKey: ['tools'] })
            setIsEditing(false)
        },
    })

    const problems = toolFormProblems(form)
    const canSave = Object.keys(problems).length === 0 && accessRequest(accessDraft).problems.length === 0

    // The form is filled when editing starts, so a refetch meanwhile can't undo what was typed.
    const handleEdit = () => {
        if (!tool) return
        setForm(formFromTool(tool))
        setAccessDraft(draftFromTool(tool))
        updateMutation.reset()
        setIsEditing(true)
    }

    const handleSave = () => {
        if (!tool || !canSave) return
        updateMutation.mutate({
            id: tool.id,
            tool_request: { ...changedToolFields(tool, form), ...accessRequest(accessDraft).fields }
        })
    }

    const handleCancelEdit = () => {
        updateMutation.reset()
        setIsEditing(false)
    }

    if (isLoading) {
        return (
            <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
                <CircularProgress />
            </Box>
        )
    }

    if (!tool) {
        return (
            <Box sx={{ p: 3 }}>
                <Alert severity="error">{errorMessage(loadError, 'Tool not found')}</Alert>
            </Box>
        )
    }

    return (
        <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
            {/* Header */}
            <Box sx={{ p: 3, borderBottom: '1px solid #2d2d30' }}>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                    <IconButton aria-label="Back to tools" onClick={() => navigate('/tools')} sx={{ mr: 2, color: '#cccccc' }}>
                        <ArrowBackIcon />
                    </IconButton>
                    <Box sx={{ flex: 1 }}>
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                            <Typography variant="h4" sx={{ color: '#cccccc' }}>
                                {tool.name}
                            </Typography>
                            <Chip
                                label={tool.tool_type}
                                size="small"
                                sx={{
                                    backgroundColor: '#007acc',
                                    color: '#ffffff',
                                }}
                            />
                            <Box
                                sx={{
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: 1,
                                }}
                            >
                                <Box
                                    sx={{
                                        width: 8,
                                        height: 8,
                                        borderRadius: '50%',
                                        backgroundColor: tool.status === 'active' ? '#4ec9b0' : '#969696',
                                    }}
                                />
                                <Typography variant="caption" sx={{ color: '#969696' }}>
                                    {tool.status}
                                </Typography>
                            </Box>
                        </Box>
                        <Typography variant="body2" sx={{ color: '#969696', mt: 1 }}>
                            {tool.description || 'No description'}
                        </Typography>
                        <Typography variant="caption" sx={{ color: '#969696', display: 'block', mt: 0.5 }}>
                            Used {tool.usage_count} times
                        </Typography>
                    </Box>
                    <Box sx={{ display: 'flex', gap: 1 }}>
                        {isEditing ? (
                            <>
                                <Button
                                    variant="outlined"
                                    startIcon={<CancelIcon />}
                                    onClick={handleCancelEdit}
                                    sx={{
                                        borderColor: '#969696',
                                        color: '#969696',
                                    }}
                                >
                                    Cancel
                                </Button>
                                <Button
                                    variant="contained"
                                    startIcon={<SaveIcon />}
                                    onClick={handleSave}
                                    disabled={updateMutation.isPending || !canSave}
                                    sx={{
                                        backgroundColor: '#007acc',
                                        '&:hover': {
                                            backgroundColor: '#005a9e',
                                        },
                                    }}
                                >
                                    Save Changes
                                </Button>
                            </>
                        ) : (
                            <PermissionGuard permission={ACCESS.tools.manage}>
                                <Button
                                    variant="outlined"
                                    startIcon={<EditIcon />}
                                    onClick={handleEdit}
                                    sx={{
                                        borderColor: '#007acc',
                                        color: '#007acc',
                                    }}
                                >
                                    Edit Tool
                                </Button>
                            </PermissionGuard>
                        )}
                    </Box>
                </Box>

                {/* Tabs */}
                <Tabs
                    value={tabValue}
                    onChange={(_, newValue) => setTabValue(newValue)}
                    sx={{
                        '& .MuiTab-root': {
                            color: '#969696',
                            '&.Mui-selected': {
                                color: '#007acc',
                            },
                        },
                        '& .MuiTabs-indicator': {
                            backgroundColor: '#007acc',
                        },
                    }}
                >
                    <Tab label="Overview" />
                    <Tab label="Code" />
                    <Tab label="Test" />
                </Tabs>
            </Box>

            {/* Content */}
            <Box sx={{ flex: 1, overflow: 'auto', p: 3 }}>
                {/* Above the tabs: Save works from any of them */}
                {updateMutation.isError && (
                    <Alert severity="error" sx={{ mb: 2 }}>
                        {errorMessage(updateMutation.error, 'Could not save the tool')}
                    </Alert>
                )}
                {isEditing && !canSave && (
                    <Alert severity="warning" sx={{ mb: 2 }}>
                        Some fields on the Overview tab need fixing before you can save.
                    </Alert>
                )}
                <TabPanel value={tabValue} index={0}>
                    {/* Overview Tab */}
                    <Card sx={{ backgroundColor: '#252526', border: '1px solid #2d2d30', mb: 2 }}>
                        <CardContent>
                            <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
                                Tool Details
                            </Typography>
                            <Box sx={{ display: 'grid', gridTemplateColumns: '200px 1fr', gap: 2 }}>
                                <Typography sx={{ color: '#969696' }}>Name:</Typography>
                                {isEditing ? (
                                    <TextField
                                        fullWidth
                                        size="small"
                                        value={form.name}
                                        inputProps={{ 'aria-label': 'Name' }}
                                        onChange={(e) => setForm({ ...form, name: e.target.value })}
                                        error={!!problems.name}
                                        helperText={problems.name}
                                    />
                                ) : (
                                    <Typography sx={{ color: '#cccccc' }}>{tool.name}</Typography>
                                )}

                                <Typography sx={{ color: '#969696' }}>Description:</Typography>
                                {isEditing ? (
                                    <TextField
                                        fullWidth
                                        size="small"
                                        multiline
                                        rows={2}
                                        value={form.description}
                                        inputProps={{ 'aria-label': 'Description' }}
                                        onChange={(e) => setForm({ ...form, description: e.target.value })}
                                    />
                                ) : (
                                    <Typography sx={{ color: '#cccccc' }}>{tool.description || 'No description'}</Typography>
                                )}

                                <Typography sx={{ color: '#969696' }}>Entry Point:</Typography>
                                {isEditing ? (
                                    <TextField
                                        fullWidth
                                        size="small"
                                        value={form.entryPoint}
                                        inputProps={{ 'aria-label': 'Entry Point' }}
                                        onChange={(e) => setForm({ ...form, entryPoint: e.target.value })}
                                    />
                                ) : (
                                    <Typography sx={{ color: '#cccccc' }}>{tool.entry_point || 'execute'}</Typography>
                                )}

                                <Typography sx={{ color: '#969696' }}>Timeout:</Typography>
                                {isEditing ? (
                                    <TextField
                                        fullWidth
                                        size="small"
                                        type="number"
                                        value={form.timeout}
                                        inputProps={{ 'aria-label': 'Timeout Seconds' }}
                                        onChange={(e) => setForm({ ...form, timeout: e.target.value })}
                                        error={!!problems.timeout}
                                        helperText={problems.timeout}
                                    />
                                ) : (
                                    <Typography sx={{ color: '#cccccc' }}>{tool.timeout_seconds || 60} seconds</Typography>
                                )}

                                <Typography sx={{ color: '#969696' }}>Version:</Typography>
                                <Typography sx={{ color: '#cccccc' }}>{tool.version}</Typography>

                                <Typography sx={{ color: '#969696' }}>Created:</Typography>
                                <Typography sx={{ color: '#cccccc' }}>
                                    {new Date(tool.created_at).toLocaleString()}
                                </Typography>

                                <Typography sx={{ color: '#969696' }}>Updated:</Typography>
                                <Typography sx={{ color: '#cccccc' }}>
                                    {new Date(tool.updated_at).toLocaleString()}
                                </Typography>
                            </Box>
                        </CardContent>
                    </Card>

                    <ToolAccessSettings
                        tool={tool}
                        editing={isEditing}
                        draft={accessDraft}
                        onChange={setAccessDraft}
                    />
                    {/* Schemas */}
                    <Card sx={{ backgroundColor: '#252526', border: '1px solid #2d2d30', mb: 2 }}>
                        <CardContent>
                            <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
                                Input Schema
                            </Typography>
                            {isEditing ? (
                                <TextField
                                    fullWidth
                                    multiline
                                    rows={6}
                                    value={form.inputSchema}
                                    inputProps={{ 'aria-label': 'Input Schema' }}
                                    onChange={(e) => setForm({ ...form, inputSchema: e.target.value })}
                                    error={!!problems.inputSchema}
                                    helperText={problems.inputSchema}
                                    sx={{
                                        '& .MuiInputBase-input': {
                                            fontFamily: 'monospace',
                                        },
                                    }}
                                />
                            ) : (
                                <Paper
                                    sx={{
                                        backgroundColor: '#1e1e1e',
                                        p: 2,
                                        overflow: 'auto',
                                    }}
                                >
                                    <pre style={{ margin: 0, color: '#d4d4d4', fontFamily: 'monospace' }}>
                                        {JSON.stringify(tool.input_schema, null, 2)}
                                    </pre>
                                </Paper>
                            )}
                        </CardContent>
                    </Card>

                    <Card sx={{ backgroundColor: '#252526', border: '1px solid #2d2d30' }}>
                        <CardContent>
                            <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
                                Output Schema
                            </Typography>
                            {isEditing ? (
                                <TextField
                                    fullWidth
                                    multiline
                                    rows={6}
                                    value={form.outputSchema}
                                    inputProps={{ 'aria-label': 'Output Schema' }}
                                    onChange={(e) => setForm({ ...form, outputSchema: e.target.value })}
                                    error={!!problems.outputSchema}
                                    helperText={problems.outputSchema}
                                    sx={{
                                        '& .MuiInputBase-input': {
                                            fontFamily: 'monospace',
                                        },
                                    }}
                                />
                            ) : (
                                <Paper
                                    sx={{
                                        backgroundColor: '#1e1e1e',
                                        p: 2,
                                        overflow: 'auto',
                                    }}
                                >
                                    <pre style={{ margin: 0, color: '#d4d4d4', fontFamily: 'monospace' }}>
                                        {JSON.stringify(tool.output_schema, null, 2)}
                                    </pre>
                                </Paper>
                            )}
                        </CardContent>
                    </Card>
                </TabPanel>

                <TabPanel value={tabValue} index={1}>
                    {/* Code Tab */}
                    <Card sx={{ backgroundColor: '#252526', border: '1px solid #2d2d30' }}>
                        <CardContent>
                            <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                                <CodeIcon sx={{ color: '#4ec9b0', mr: 1 }} />
                                <Typography variant="h6" sx={{ color: '#cccccc' }}>
                                    Tool Code
                                </Typography>
                            </Box>
                            {isEditing ? (
                                <TextField
                                    fullWidth
                                    multiline
                                    rows={20}
                                    value={form.code}
                                    inputProps={{ 'aria-label': 'Code' }}
                                    onChange={(e) => setForm({ ...form, code: e.target.value })}
                                    sx={{
                                        '& .MuiInputBase-input': {
                                            fontFamily: 'monospace',
                                            fontSize: '14px',
                                        },
                                    }}
                                />
                            ) : (
                                <Paper
                                    sx={{
                                        backgroundColor: '#1e1e1e',
                                        p: 2,
                                        overflow: 'auto',
                                        maxHeight: '600px',
                                    }}
                                >
                                    <pre style={{ margin: 0, color: '#d4d4d4', fontFamily: 'monospace', fontSize: '14px' }}>
                                        {tool.code || 'No code available'}
                                    </pre>
                                </Paper>
                            )}
                        </CardContent>
                    </Card>
                </TabPanel>

                <TabPanel value={tabValue} index={2}>
                    {/* Test Tab */}
                    <Card sx={{ backgroundColor: '#252526', border: '1px solid #2d2d30', mb: 2 }}>
                        <CardContent>
                            <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
                                Test Tool Execution
                            </Typography>

                            <ToolTestPanel tool={tool} />
                        </CardContent>
                    </Card>
                </TabPanel>
            </Box>
        </Box>
    )
}

export default ToolDetailWorkspace
