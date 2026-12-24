import { describe, expect, it } from 'vitest'
import type { Alert } from '../api/monitoring'
import { alertColor, dismiss, visibleAlerts } from './monitoringAlerts'

const alert = (message: string, minute: number) =>
    ({ message, severity: 'warning', timestamp: `2026-12-20T10:0${minute}:00+00:00` }) as Alert

describe('visibleAlerts', () => {
    const alerts = [alert('High CPU', 3), alert('Disk', 2), alert('High CPU', 1)]

    it('shows the newest alert per message and counts the repeats', () => {
        expect(visibleAlerts(alerts, {})).toEqual({ shown: [alerts[0], alerts[1]], hidden: 1 })
    })

    it('does not bring back an older repeat of a dismissed alert', () => {
        const dismissed = dismiss({}, [alerts[0]])
        expect(visibleAlerts(alerts, dismissed)).toEqual({ shown: [alerts[1]], hidden: 0 })
    })

    it('shows a dismissed alert again when it happens again', () => {
        const again = alert('High CPU', 5)
        expect(visibleAlerts([again, ...alerts], dismiss({}, alerts.slice(0, 2))).shown).toEqual([again])
    })

    it('shows at most five', () => {
        const many = ['a', 'b', 'c', 'd', 'e', 'f'].map(m => alert(m, 1))
        expect(visibleAlerts(many, {})).toMatchObject({ hidden: 1, shown: { length: 5 } })
    })

    it('maps severities to colours', () => {
        expect(['critical', 'warning', 'other'].map(alertColor)).toEqual(['error', 'warning', 'info'])
    })
})
