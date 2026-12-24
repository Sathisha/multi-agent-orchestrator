import type { ModelRetirement } from '../api/llmModels'

/** "14 January 2027". The API sends a plain date, so no time zone may shift it. */
export const formatShutdownDate = (date: string): string =>
    new Date(`${date}T00:00:00Z`).toLocaleDateString('en-GB', {
        day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
    })

/** "shuts down 14 January 2027" or "shut down 23 October 2026". */
export const shutdownLabel = (retirement: ModelRetirement): string =>
    `${retirement.is_shut_down ? 'shut down' : 'shuts down'} ${formatShutdownDate(retirement.shutdown_date)}`

/** The retirement of a configured model, or undefined. */
export const retirementOf = (
    retirements: ModelRetirement[], provider: string, model: string,
): ModelRetirement | undefined =>
    retirements.find(r => r.provider === provider && r.model === model.trim().toLowerCase())
