import React from 'react'
import { Box, Button, Checkbox, FormControlLabel, IconButton, MenuItem, TextField, Typography } from '@mui/material'
import { Add as AddIcon, Delete as DeleteIcon } from '@mui/icons-material'
import { FIELD_TYPES, fieldNameProblem, type StepInputField, type StepInputFieldType } from '../../utils/stepInput'

interface Props {
    fields: StepInputField[]
    onChange: (fields: StepInputField[]) => void
}

/** Edits the questions of a workflow input step. */
const InputFieldsEditor: React.FC<Props> = ({ fields, onChange }) => {
    const update = (index: number, change: Partial<StepInputField>) =>
        onChange(fields.map((f, i) => (i === index ? { ...f, ...change } : f)))

    // Options and default belong to the old type.
    const changeType = (index: number, type: StepInputFieldType) =>
        update(index, { type, default: undefined, options: type === 'select' ? fields[index].options ?? [] : undefined })

    const add = () => {
        let n = fields.length + 1
        while (fields.some((f) => f.name === `field_${n}`)) n += 1
        onChange([...fields, { name: `field_${n}`, type: 'text', required: true }])
    }

    return (
        <Box sx={{ mb: 2 }}>
            <Typography variant="subtitle2">Fields</Typography>
            <Typography variant="caption" color="text.secondary" component="div" sx={{ mb: 1 }}>
                A field named like a value that reaches this step (for example message, or content after an agent)
                starts with that value, so the person can edit it.
            </Typography>
            {fields.map((field, index) => {
                const others = fields.filter((_, i) => i !== index).map((f) => f.name)
                const problem = fieldNameProblem(field.name, others)
                return (
                    <Box key={index} data-testid="input-field" sx={{ border: '1px solid', borderColor: 'divider', borderRadius: 1, p: 1.5, mb: 1 }}>
                        <Box sx={{ display: 'flex', gap: 1, alignItems: 'flex-start', mb: 1.5 }}>
                            <TextField
                                id={`field-name-${index}`} label="Name" size="small" fullWidth value={field.name}
                                error={!!problem} helperText={problem}
                                onChange={(e) => update(index, { name: e.target.value })}
                            />
                            <IconButton size="small" aria-label={`Remove field ${field.name}`}
                                onClick={() => onChange(fields.filter((_, i) => i !== index))}>
                                <DeleteIcon fontSize="small" />
                            </IconButton>
                        </Box>
                        <TextField
                            id={`field-label-${index}`} label="Question" size="small" fullWidth value={field.label ?? ''}
                            placeholder={field.name} sx={{ mb: 1.5 }}
                            onChange={(e) => update(index, { label: e.target.value || undefined })}
                        />
                        <TextField
                            select id={`field-type-${index}`} label="Answer" size="small" fullWidth value={field.type ?? 'text'}
                            onChange={(e) => changeType(index, e.target.value as StepInputFieldType)}
                        >
                            {FIELD_TYPES.map((t) => <MenuItem key={t.value} value={t.value}>{t.label}</MenuItem>)}
                        </TextField>
                        {field.type === 'select' && (
                            <TextField
                                id={`field-options-${index}`} label="Choices, one per line" size="small" fullWidth multiline minRows={2}
                                value={(field.options ?? []).join('\n')} sx={{ mt: 1.5 }}
                                onChange={(e) => update(index, { options: e.target.value.split('\n'), default: undefined })}
                            />
                        )}
                        {field.type !== 'boolean' && (
                            <FormControlLabel
                                label="Required"
                                control={<Checkbox size="small" checked={!!field.required}
                                    onChange={(e) => update(index, { required: e.target.checked })} />}
                            />
                        )}
                    </Box>
                )
            })}
            <Button size="small" startIcon={<AddIcon />} onClick={add} disabled={fields.length >= 20}>Add field</Button>
        </Box>
    )
}

/** Drops blank choices, which only matter while typing. */
export const tidyFields = (fields: StepInputField[]): StepInputField[] =>
    fields.map((f) => (f.type === 'select'
        ? { ...f, options: Array.from(new Set((f.options ?? []).map((o) => o.trim()).filter(Boolean))) }
        : f))

export default InputFieldsEditor
