import type { Schemas } from '../api/typed'

/** A question of a workflow input step (node config `fields`). */
export type StepInputField = Schemas['StepInputField']
/** Form state: checkboxes hold a boolean, everything else the text in the box. */
export type StepInputDraft = Record<string, string | boolean>
export type StepInputFieldType = NonNullable<StepInputField['type']>

export const FIELD_TYPES: { value: StepInputFieldType, label: string }[] = [
    { value: 'text', label: 'Short text' },
    { value: 'multiline', label: 'Long text' },
    { value: 'number', label: 'Number' },
    { value: 'boolean', label: 'Yes or no' },
    { value: 'select', label: 'Choice from a list' },
]

/** What the form starts with. The server already put the incoming data in the defaults. */
export const startingDraft = (fields: StepInputField[]): StepInputDraft =>
    Object.fromEntries(fields.map((f) => [
        f.name,
        f.type === 'boolean' ? f.default === true : f.default == null ? '' : String(f.default),
    ]))

/** The answers to send: numbers as numbers, an emptied number or choice as null. */
export const answersFromDraft = (fields: StepInputField[], draft: StepInputDraft): Record<string, unknown> =>
    Object.fromEntries(fields.map((f) => {
        const value = draft[f.name]
        if (f.type === 'boolean') return [f.name, value === true]
        const text = String(value ?? '')
        if (f.type === 'number') return [f.name, text.trim() === '' ? null : Number(text)]
        if (f.type === 'select') return [f.name, text || null]
        return [f.name, text]
    }))

/** Whether a required question still has no answer. */
export const isMissingAnswers = (fields: StepInputField[], draft: StepInputDraft): boolean =>
    fields.some((f) => f.required && f.type !== 'boolean' && !String(draft[f.name] ?? '').trim())

const NAME = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/

/** Why a field name can't be used, or undefined. Same rules as the backend (shared/schemas/step_input.py). */
export const fieldNameProblem = (name: string, others: string[]): string | undefined => {
    if (!NAME.test(name)) return 'Letters, digits and _, not starting with a digit'
    if (name === 'approval') return 'This name is reserved'
    if (others.includes(name)) return 'Used twice'
    return undefined
}
