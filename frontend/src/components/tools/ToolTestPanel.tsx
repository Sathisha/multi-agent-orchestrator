import React, { useState } from 'react'
import { Alert, Box, Button, CircularProgress, Paper, TextField, Typography } from '@mui/material'
import { PlayArrow as PlayArrowIcon } from '@mui/icons-material'
import { executeTool, Tool, ToolExecutionResponse } from '../../api/tools'
import { ACCESS } from '../../auth/permissions'
import { errorMessage } from '../../utils/errors'
import { formatJson, parseJsonObject } from '../../utils/jsonField'
import PermissionGuard from '../PermissionGuard'

/** Runs a tool with typed-in inputs and shows what came back. */
const ToolTestPanel: React.FC<{ tool: Tool }> = ({ tool }) => {
    const [inputs, setInputs] = useState('{}')
    const [context, setContext] = useState('{}')
    const [result, setResult] = useState<ToolExecutionResponse | null>(null)
    const [error, setError] = useState<string | null>(null)
    const [running, setRunning] = useState(false)

    const parsedInputs = parseJsonObject(inputs)
    const parsedContext = parseJsonObject(context)

    const run = async () => {
        if (!parsedInputs.value || !parsedContext.value) return
        setRunning(true)
        setError(null)
        setResult(null)
        try {
            const response = await executeTool(tool.id, parsedInputs.value, parsedContext.value, tool.timeout_seconds)
            // A tool that raised still answers 200, with the reason in `error`.
            if (response.status === 'success') setResult(response)
            else setError(response.error || 'The tool failed without a message')
        } catch (e) {
            setError(errorMessage(e, 'Could not run the tool'))
        } finally {
            setRunning(false)
        }
    }

    const mono = { mb: 2, '& .MuiInputBase-input': { fontFamily: 'monospace' } }

    return (
        <>
            <TextField
                margin="dense"
                label="Inputs (JSON)"
                fullWidth
                multiline
                rows={6}
                value={inputs}
                onChange={(e) => setInputs(e.target.value)}
                error={!!parsedInputs.problem}
                helperText={parsedInputs.problem}
                sx={mono}
            />
            <TextField
                margin="dense"
                label="Context (JSON, optional)"
                fullWidth
                multiline
                rows={4}
                value={context}
                onChange={(e) => setContext(e.target.value)}
                error={!!parsedContext.problem}
                helperText={parsedContext.problem}
                sx={mono}
            />
            <PermissionGuard permission={ACCESS.tools.execute}>
                <Button
                    variant="contained"
                    onClick={run}
                    disabled={running || !!parsedInputs.problem || !!parsedContext.problem}
                    startIcon={running ? <CircularProgress size={20} /> : <PlayArrowIcon />}
                    sx={{ mb: 2 }}
                >
                    {running ? 'Executing...' : 'Execute Test'}
                </Button>
            </PermissionGuard>

            {error && (
                <Alert severity="error">
                    <Typography variant="subtitle2">Execution failed</Typography>
                    <Box component="pre" sx={{ m: 0, whiteSpace: 'pre-wrap', fontFamily: 'monospace' }}>{error}</Box>
                </Alert>
            )}
            {result && (
                <Paper sx={{ p: 2, border: '1px solid #4ec9b0', backgroundColor: '#1e1e1e', overflow: 'auto' }}>
                    <Typography variant="h6" sx={{ color: '#4ec9b0', mb: 1 }}>✓ Execution Successful</Typography>
                    <Box component="pre" sx={{ m: 0, color: '#d4d4d4', fontFamily: 'monospace' }}>{formatJson(result)}</Box>
                </Paper>
            )}
        </>
    )
}

export default ToolTestPanel
