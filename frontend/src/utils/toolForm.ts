import type { CreateToolRequest, Tool } from '../api/tools'
import { formatJson, parseJsonObject } from './jsonField'

/** What the tool forms edit. Schemas and the timeout stay text, so half-typed input isn't lost. */
export interface ToolForm {
    name: string
    description: string
    entryPoint: string
    code: string
    inputSchema: string
    outputSchema: string
    timeout: string
}

export const NEW_TOOL: ToolForm = {
    name: '',
    description: '',
    entryPoint: 'execute',
    code: 'def execute(inputs, context=None):\n    return {"result": "Hello World"}',
    inputSchema: '{}',
    outputSchema: '{}',
    timeout: '60',
}

export const formFromTool = (tool: Tool): ToolForm => ({
    name: tool.name,
    description: tool.description || '',
    entryPoint: tool.entry_point || 'execute',
    code: tool.code || '',
    inputSchema: formatJson(tool.input_schema),
    outputSchema: formatJson(tool.output_schema),
    timeout: String(tool.timeout_seconds || 60),
})

export type ToolFormProblems = Partial<Record<keyof ToolForm, string>>

export const toolFormProblems = (form: ToolForm): ToolFormProblems => {
    const problems: ToolFormProblems = {}
    if (!form.name.trim()) problems.name = 'Enter a name'
    const input = parseJsonObject(form.inputSchema).problem
    if (input) problems.inputSchema = input
    const output = parseJsonObject(form.outputSchema).problem
    if (output) problems.outputSchema = output
    if (!/^[1-9]\d*$/.test(form.timeout.trim())) problems.timeout = 'Enter a whole number of seconds'
    return problems
}

/** The fields of a valid form (see toolFormProblems) as the API takes them. */
export const toolFields = (form: ToolForm) => ({
    name: form.name.trim(),
    description: form.description,
    code: form.code,
    input_schema: parseJsonObject(form.inputSchema).value,
    output_schema: parseJsonObject(form.outputSchema).value,
    entry_point: form.entryPoint.trim() || 'execute',
    timeout_seconds: Number(form.timeout),
})

/**
 * Only what differs from the stored tool. Sending unchanged code would make the
 * server validate it again and turn an active tool back into a draft.
 */
export const changedToolFields = (tool: Tool, form: ToolForm): Partial<CreateToolRequest> => {
    const before = toolFields(formFromTool(tool))
    return Object.fromEntries(
        Object.entries(toolFields(form)).filter(
            ([key, value]) => JSON.stringify(value) !== JSON.stringify(before[key as keyof typeof before]),
        ),
    )
}
