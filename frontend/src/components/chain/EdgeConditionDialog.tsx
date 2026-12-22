import React, { useState, useEffect } from 'react'
import {
    Dialog,
    DialogTitle,
    DialogContent,
    DialogActions,
    Button,
    TextField,
    Box,
    Typography,
    Select,
    MenuItem,
    FormControl,
    InputLabel,
    IconButton,
    Autocomplete
} from '@mui/material'
import { Delete as DeleteIcon, Add as AddIcon } from '@mui/icons-material'

// Top-level keys of an agent node's output. With the standard response format the
// output is {thought, status, data, message}; otherwise it has content.
// approval.decision is set by an approval step: approved, rejected or expired.
const FIELD_OPTIONS = ['content', 'status', 'message', 'data', 'metadata', 'approval.decision']

// Older chains saved "equals" from this dialog; show them as "eq".
const OPERATOR_ALIASES: Record<string, string> = { equals: 'eq', not_equals: 'neq' }

interface Condition {
    field: string
    operator: string
    value: string
}

const NO_CONDITIONS: Condition[] = []

interface EdgeConditionDialogProps {
    open: boolean
    onClose: () => void
    onSave: (label: string, conditions: Condition[]) => void
    initialLabel?: string
    initialConditions?: Condition[]
}

const EdgeConditionDialog: React.FC<EdgeConditionDialogProps> = ({
    open,
    onClose,
    onSave,
    initialLabel = '',
    initialConditions = NO_CONDITIONS
}) => {
    const [label, setLabel] = useState(initialLabel)
    const [conditions, setConditions] = useState<Condition[]>(initialConditions)

    // Load the edge's settings each time the dialog opens. Only `open` triggers this, so a
    // re-render of the parent (which passes a new array) doesn't wipe edits in progress.
    useEffect(() => {
        if (!open) return
        setLabel(initialLabel)
        setConditions(initialConditions.length > 0
            ? initialConditions.map(c => ({ ...c, operator: OPERATOR_ALIASES[c.operator] ?? c.operator }))
            : [{ field: 'content', operator: 'contains', value: '' }])
    }, [open]) // eslint-disable-line react-hooks/exhaustive-deps

    const handleConditionChange = (index: number, field: keyof Condition, value: string) => {
        // Functional update: the field box can report a change from an earlier render's closure.
        setConditions(prev => prev.map((c, i) => (i === index ? { ...c, [field]: value } : c)))
    }

    const addCondition = () => {
        setConditions([...conditions, { field: 'content', operator: 'contains', value: '' }])
    }

    const removeCondition = (index: number) => {
        const newConditions = conditions.filter((_, i) => i !== index)
        setConditions(newConditions)
    }

    const handleSave = () => {
        onSave(label, conditions)
        onClose()
    }

    return (
        <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
            <DialogTitle>Configure Edge Condition</DialogTitle>
            <DialogContent>
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, pt: 1 }}>
                    <TextField
                        label="Label (displayed on edge)"
                        value={label}
                        onChange={(e) => setLabel(e.target.value)}
                        fullWidth
                    />

                    <Typography variant="subtitle2" sx={{ mt: 1 }}>Conditions (All must match)</Typography>

                    {conditions.map((condition, index) => (
                        <Box key={index} sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
                            <Autocomplete
                                freeSolo
                                size="small"
                                sx={{ minWidth: 160 }}
                                options={FIELD_OPTIONS}
                                value={condition.field}
                                onInputChange={(_, value) => handleConditionChange(index, 'field', value)}
                                renderInput={(params) => (
                                    <TextField {...params} label="Field" helperText="Dots reach nested keys, e.g. data.category" />
                                )}
                            />

                            <FormControl size="small" sx={{ minWidth: 120 }}>
                                <InputLabel>Operator</InputLabel>
                                <Select
                                    label="Operator"
                                    value={condition.operator}
                                    onChange={(e) => handleConditionChange(index, 'operator', e.target.value)}
                                >
                                    <MenuItem value="contains">Contains</MenuItem>
                                    <MenuItem value="eq">Equals</MenuItem>
                                    <MenuItem value="neq">Not Equals</MenuItem>
                                    <MenuItem value="startswith">Starts With</MenuItem>
                                    <MenuItem value="endswith">Ends With</MenuItem>
                                    <MenuItem value="exists">Exists</MenuItem>
                                </Select>
                            </FormControl>

                            <TextField
                                label="Value"
                                size="small"
                                value={condition.value}
                                onChange={(e) => handleConditionChange(index, 'value', e.target.value)}
                                fullWidth
                            />

                            <IconButton size="small" onClick={() => removeCondition(index)} color="error">
                                <DeleteIcon />
                            </IconButton>
                        </Box>
                    ))}

                    <Button startIcon={<AddIcon />} onClick={addCondition} size="small" sx={{ alignSelf: 'flex-start' }}>
                        Add Condition
                    </Button>
                </Box>
            </DialogContent>
            <DialogActions>
                <Button onClick={onClose}>Cancel</Button>
                <Button onClick={handleSave} variant="contained" color="primary">
                    Save
                </Button>
            </DialogActions>
        </Dialog>
    )
}

export default EdgeConditionDialog
