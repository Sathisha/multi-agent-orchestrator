import type { Alert } from '../api/monitoring'

/** For each dismissed message, the time of the newest alert that was dismissed with it. */
export type DismissedAlerts = Record<string, number>

const MAX_SHOWN = 5

/** The newest alert per message (the API lists newest first), and how many repeats that hides. */
export const visibleAlerts = (alerts: Alert[], dismissed: DismissedAlerts) => {
    const open = alerts.filter(alert => !(Date.parse(alert.timestamp) <= dismissed[alert.message]))
    const unique = open.filter((alert, i) => open.findIndex(other => other.message === alert.message) === i)
    return { shown: unique.slice(0, MAX_SHOWN), hidden: open.length - Math.min(unique.length, MAX_SHOWN) }
}

/** Dismisses the alerts and every older one with the same message. */
export const dismiss = (dismissed: DismissedAlerts, alerts: Alert[]): DismissedAlerts => ({
    ...dismissed,
    ...Object.fromEntries(alerts.map(alert => [alert.message, Date.parse(alert.timestamp)])),
})

/** The backend's severities, as the colours MUI knows. */
export const alertColor = (severity: string): 'error' | 'warning' | 'info' => {
    if (severity === 'critical' || severity === 'error') return 'error'
    return severity === 'warning' ? 'warning' : 'info'
}
