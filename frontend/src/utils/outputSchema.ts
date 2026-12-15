/** Parse the output schema text box: empty means no schema. */
export function parseOutputSchema(text: string): { schema: Record<string, unknown> | null; error?: string } {
    if (!text.trim()) return { schema: null }
    let value: unknown
    try {
        value = JSON.parse(text)
    } catch {
        return { schema: null, error: 'Not valid JSON' }
    }
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
        return { schema: null, error: 'Must be a JSON object' }
    }
    if ((value as Record<string, unknown>).type !== 'object') {
        return { schema: null, error: 'The root must have "type": "object"' }
    }
    return { schema: value as Record<string, unknown> }
}
