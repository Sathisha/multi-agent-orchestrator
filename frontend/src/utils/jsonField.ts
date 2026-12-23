/** Text of a JSON object field, as typed: the object, or what is wrong with it. */
export function parseJsonObject(text: string): { value?: Record<string, any>; problem?: string } {
    if (!text.trim()) return { value: {} }
    try {
        const value = JSON.parse(text)
        if (value === null || typeof value !== 'object' || Array.isArray(value)) {
            return { problem: 'Enter a JSON object, such as {"type": "object"}' }
        }
        return { value }
    } catch {
        return { problem: 'Not valid JSON' }
    }
}

export const formatJson = (value: unknown): string => JSON.stringify(value ?? {}, null, 2)
