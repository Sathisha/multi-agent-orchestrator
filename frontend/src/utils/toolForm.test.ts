import { describe, expect, it } from 'vitest'
import type { Tool } from '../api/tools'
import { changedToolFields, formFromTool, NEW_TOOL, toolFields, toolFormProblems } from './toolForm'

const tool = {
    id: 't1', name: 'adder', description: 'Adds', code: 'def execute(i): ...', entry_point: 'execute',
    input_schema: { type: 'object' }, output_schema: {}, timeout_seconds: 30,
} as unknown as Tool

describe('toolForm', () => {
    it('starts a new tool with code that has real line breaks', () => {
        expect(NEW_TOOL.code.split('\n')).toHaveLength(2)
        expect(NEW_TOOL.code).not.toContain('\\n')
    })

    it('sends only what changed', () => {
        const form = formFromTool(tool)
        expect(changedToolFields(tool, form)).toEqual({})
        expect(changedToolFields(tool, { ...form, description: 'Adds two', timeout: '45' }))
            .toEqual({ description: 'Adds two', timeout_seconds: 45 })
    })

    it('ignores a schema that was only reformatted', () => {
        expect(changedToolFields(tool, { ...formFromTool(tool), inputSchema: '{"type":"object"}' })).toEqual({})
    })

    it('names what blocks saving', () => {
        expect(toolFormProblems({ ...NEW_TOOL, inputSchema: '{"a"', outputSchema: '[]', timeout: '' })).toEqual({
            name: 'Enter a name',
            inputSchema: 'Not valid JSON',
            outputSchema: expect.stringContaining('Enter a JSON object'),
            timeout: 'Enter a whole number of seconds',
        })
    })

    it('reads empty schemas as {}', () => {
        expect(toolFields({ ...NEW_TOOL, name: 'x', inputSchema: ' ' }).input_schema).toEqual({})
    })
})
