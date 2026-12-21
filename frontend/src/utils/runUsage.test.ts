import { describe, expect, it } from 'vitest'
import { formatCost, formatRunUsage, formatTokens } from './runUsage'

describe('run usage formatting', () => {
    it('formats tokens with separators', () => {
        expect(formatTokens(12345)).toBe('12,345 tokens')
        expect(formatTokens(null)).toBe('-')
    })

    it('formats cost, small amounts with two significant digits', () => {
        expect(formatCost(1.234)).toBe('$1.23')
        expect(formatCost(0.000123)).toBe('$0.00012')
        expect(formatCost(0)).toBe('$0')
        expect(formatCost(null)).toBe('cost unknown')
    })

    it('combines both, or gives null without usage', () => {
        expect(formatRunUsage({ tokens_used: 1500, cost: 0.02 })).toBe('1,500 tokens · $0.02')
        expect(formatRunUsage({ tokens_used: 10, cost: null })).toBe('10 tokens · cost unknown')
        expect(formatRunUsage({ tokens_used: null, cost: null })).toBeNull()
        expect(formatRunUsage(undefined)).toBeNull()
    })
})
