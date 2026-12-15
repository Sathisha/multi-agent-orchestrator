import { describe, expect, it } from 'vitest'
import { parseOutputSchema } from './outputSchema'

describe('parseOutputSchema', () => {
    it('treats an empty box as no schema', () => {
        expect(parseOutputSchema('  ')).toEqual({ schema: null })
    })

    it('accepts an object schema', () => {
        const result = parseOutputSchema('{"type": "object", "properties": {"a": {"type": "string"}}}')
        expect(result.error).toBeUndefined()
        expect(result.schema).toEqual({ type: 'object', properties: { a: { type: 'string' } } })
    })

    it('rejects invalid JSON', () => {
        expect(parseOutputSchema('{type: object}').error).toBe('Not valid JSON')
    })

    it('rejects a root that is not an object schema', () => {
        expect(parseOutputSchema('[]').error).toBe('Must be a JSON object')
        expect(parseOutputSchema('{"type": "string"}').error).toBe('The root must have "type": "object"')
    })
})
