import React, { useState } from 'react'
import { Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField } from '@mui/material'
import { ToolForm, toolFormProblems } from '../../utils/toolForm'

interface ToolFormDialogProps {
    title: string
    submitLabel: string
    initial: ToolForm
    saving: boolean
    /** Why the last save failed, if it did. */
    error?: string | null
    onSubmit: (form: ToolForm) => void
    onClose: () => void
}

/** The create and edit form of a tool. Mount it when it opens, so it starts from `initial`. */
const ToolFormDialog: React.FC<ToolFormDialogProps> = ({ title, submitLabel, initial, saving, error, onSubmit, onClose }) => {
    const [form, setForm] = useState(initial)
    const problems = toolFormProblems(form)

    const field = (key: keyof ToolForm, label: string, rows?: number) => (
        <TextField
            margin="dense"
            label={label}
            fullWidth
            multiline={!!rows}
            rows={rows}
            type={key === 'timeout' ? 'number' : undefined}
            value={form[key]}
            onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            // An empty name only blocks saving; no need to flag it before anything is typed.
            error={key !== 'name' && !!problems[key]}
            helperText={key !== 'name' ? problems[key] : undefined}
            sx={{ mb: 2 }}
        />
    )

    return (
        <Dialog open onClose={onClose} maxWidth="md" fullWidth>
            <DialogTitle>{title}</DialogTitle>
            <DialogContent>
                {error && <Alert severity="error" sx={{ mb: 1 }}>{error}</Alert>}
                {field('name', 'Name')}
                {field('description', 'Description', 2)}
                {field('entryPoint', 'Entry Point')}
                {field('code', 'Code', 10)}
                {field('inputSchema', 'Input Schema (JSON)', 4)}
                {field('outputSchema', 'Output Schema (JSON)', 4)}
                {field('timeout', 'Timeout Seconds')}
            </DialogContent>
            <DialogActions>
                <Button onClick={onClose}>Cancel</Button>
                <Button onClick={() => onSubmit(form)} disabled={saving || Object.keys(problems).length > 0}>
                    {submitLabel}
                </Button>
            </DialogActions>
        </Dialog>
    )
}

export default ToolFormDialog
