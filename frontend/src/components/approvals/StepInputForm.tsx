import React from 'react'
import { Box, Checkbox, FormControlLabel, MenuItem, TextField } from '@mui/material'
import type { StepInputDraft, StepInputField } from '../../utils/stepInput'

interface Props {
    fields: StepInputField[]
    draft: StepInputDraft
    onChange: (draft: StepInputDraft) => void
    disabled?: boolean
}

/** The questions of a workflow input step. */
const StepInputForm: React.FC<Props> = ({ fields, draft, onChange, disabled }) => (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
        {fields.map((field) => {
            const label = field.label || field.name
            const value = draft[field.name]
            const set = (next: string | boolean) => onChange({ ...draft, [field.name]: next })
            if (field.type === 'boolean') {
                return (
                    <FormControlLabel
                        key={field.name}
                        label={label}
                        control={<Checkbox checked={value === true} disabled={disabled} onChange={(e) => set(e.target.checked)} />}
                    />
                )
            }
            return (
                <TextField
                    key={field.name}
                    id={`step-input-${field.name}`}
                    label={label}
                    value={value ?? ''}
                    onChange={(e) => set(e.target.value)}
                    required={field.required}
                    disabled={disabled}
                    fullWidth
                    size="small"
                    select={field.type === 'select'}
                    type={field.type === 'number' ? 'number' : 'text'}
                    inputProps={field.type === 'number' ? { step: 'any' } : undefined}
                    multiline={field.type === 'multiline'}
                    minRows={field.type === 'multiline' ? 4 : undefined}
                    maxRows={field.type === 'multiline' ? 16 : undefined}
                >
                    {field.type === 'select' && [
                        ...(field.required ? [] : [<MenuItem key="" value=""><em>None</em></MenuItem>]),
                        ...(field.options ?? []).map((o) => <MenuItem key={`o-${o}`} value={o}>{o}</MenuItem>),
                    ]}
                </TextField>
            )
        })}
    </Box>
)

export default StepInputForm
