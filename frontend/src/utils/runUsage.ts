// Formatting of a run's token usage and cost for the run views.

export interface RunUsage {
    tokens_used?: number | null
    cost?: number | null
}

export const formatTokens = (tokens?: number | null): string =>
    tokens == null ? '-' : `${tokens.toLocaleString('en-US')} tokens`

/** Cost in USD; null means the model has no known price, so it reads "cost unknown". */
export const formatCost = (cost?: number | null): string => {
    if (cost == null) return 'cost unknown'
    if (cost === 0) return '$0'
    if (cost < 0.01) return `$${cost.toPrecision(2)}`
    return `$${cost.toFixed(2)}`
}

/** "1,234 tokens · $0.012", or null when the run recorded no usage. */
export const formatRunUsage = (usage?: RunUsage | null): string | null => {
    if (!usage || usage.tokens_used == null) return null
    return `${formatTokens(usage.tokens_used)} · ${formatCost(usage.cost)}`
}
