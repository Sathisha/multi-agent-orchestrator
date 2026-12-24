// @vitest-environment jsdom
import React from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { renderWithProviders } from '../test/render'

const api = vi.hoisted(() => ({
    getHealthStatus: vi.fn(),
    getAlerts: vi.fn(),
    getDashboardStats: vi.fn(),
    getMetricsHistory: vi.fn(),
}))
vi.mock('../api/monitoring', () => api)

import MonitoringWorkspace from './MonitoringWorkspace'
import MonitoringExplorer from '../components/explorers/MonitoringExplorer'

const check = (status: string, details: object | null) => ({ status, duration_ms: 1, error: null, details })
// Shaped like GET /monitoring/health
const health = (overrides: object = {}) => ({
    overall_status: 'healthy',
    timestamp: '2026-12-20T10:00:00',
    health_checks: {
        system_resources: check('healthy', { cpu_percent: 12.34, memory_percent: 50, disk_percent: 70 }),
        database: check('healthy', { pool_size: 10, checked_out_connections: 0 }),
        redis: check('healthy', { used_memory_mb: 1.5, connected_clients: 4 }),
        external_services: check('degraded', {
            'mcp-bridge': { status: 'unhealthy', error: 'refused' },
            'tool-runner': { status: 'healthy' },
        }),
        llm_providers: check('healthy', { ollama: { status: 'healthy' } }),
        ...overrides,
    },
})
const alert = (message: string, severity = 'warning') =>
    ({ message, severity, type: 'system', threshold: 80, acknowledged: '0', timestamp: '2026-12-20T10:00:00+00:00' })

/** The row of a card that starts with `label`. */
const row = (label: string) => within(screen.getByText(label).parentElement!)

beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getHealthStatus.mockResolvedValue(health())
    api.getAlerts.mockResolvedValue({ alerts: [], count: 0 })
    api.getDashboardStats.mockResolvedValue({ agents: { active: 28 }, workflows: { total: 3 } })
    api.getMetricsHistory.mockResolvedValue([])
})
afterEach(() => {
    vi.useRealTimers()
})

describe('MonitoringWorkspace', () => {
    it('shows resources in percent and agents as a count', async () => {
        renderWithProviders(<MonitoringWorkspace />)
        expect(await screen.findByText('12.3')).toBeInTheDocument()
        expect(await screen.findByText('28')).toBeInTheDocument()
        expect(screen.getAllByRole('progressbar')).toHaveLength(3)
        expect(screen.getByText('System Status: HEALTHY')).toBeInTheDocument()
    })

    it('shows the database and cache figures, zero included', async () => {
        renderWithProviders(<MonitoringWorkspace />)
        await screen.findByText('Database')
        expect(row('Active Connections').getByText('0')).toBeInTheDocument()
        expect(row('Memory Used').getByText('1.5 MB')).toBeInTheDocument()
        expect(row('Connected Clients').getByText('4')).toBeInTheDocument()
    })

    it('shows which services are down', async () => {
        renderWithProviders(<MonitoringWorkspace />)
        await screen.findByText('Services')
        expect(row('mcp-bridge').getByText('DOWN')).toBeInTheDocument()
        expect(row('tool-runner').getByText('UP')).toBeInTheDocument()
        expect(row('ollama').getByText('UP')).toBeInTheDocument()
        expect(row('Services').getByText('DEGRADED')).toBeInTheDocument()
    })

    it('says so when the status cannot be loaded, instead of showing zeros', async () => {
        api.getHealthStatus.mockRejectedValue({ response: { data: { detail: 'Failed to get health status' } } })
        renderWithProviders(<MonitoringWorkspace />)
        expect(await screen.findByText('Failed to get health status')).toBeInTheDocument()
        expect(screen.getByText('System Status: UNKNOWN')).toBeInTheDocument()
        expect(screen.queryByText('0.0')).not.toBeInTheDocument()
    })

    it('closes an alert, critical ones included', async () => {
        api.getAlerts.mockResolvedValue({ alerts: [alert('Disk almost full', 'critical'), alert('High CPU'), alert('High CPU')], count: 3 })
        renderWithProviders(<MonitoringWorkspace />)

        const critical = (await screen.findByText('Disk almost full')).closest('[role="alert"]') as HTMLElement
        expect(critical).toHaveClass('MuiAlert-standardError')
        expect(screen.getByText('(1 more alert hidden)')).toBeInTheDocument()

        fireEvent.click(within(critical).getByRole('button', { name: 'Close' }))
        expect(screen.queryByText('Disk almost full')).not.toBeInTheDocument()
        expect(screen.getByText('High CPU')).toBeInTheDocument()
    })

    it('puts alerts away after a minute', async () => {
        vi.useFakeTimers({ shouldAdvanceTime: true })
        api.getAlerts.mockResolvedValue({ alerts: [alert('High CPU')], count: 1 })
        renderWithProviders(<MonitoringWorkspace />)
        await screen.findByText('High CPU')
        await act(() => vi.advanceTimersByTimeAsync(61_000))
        expect(screen.queryByText('High CPU')).not.toBeInTheDocument()
    })

    it('refreshes everything on the page', async () => {
        renderWithProviders(<MonitoringWorkspace />)
        fireEvent.click(await screen.findByLabelText('Refresh Data'))
        await waitFor(() => {
            expect(api.getHealthStatus).toHaveBeenCalledTimes(2)
            expect(api.getAlerts).toHaveBeenCalledTimes(2)
            expect(api.getDashboardStats).toHaveBeenCalledTimes(2)
            expect(api.getMetricsHistory).toHaveBeenCalledTimes(6)
        })
    })

    it('names the charts that have no data', async () => {
        renderWithProviders(<MonitoringWorkspace />)
        expect(await screen.findByText('CPU Load History: no data available')).toBeInTheDocument()
    })
})

describe('MonitoringExplorer', () => {
    it('shows the same figures and refreshes them without folding the list', async () => {
        renderWithProviders(<MonitoringExplorer />)
        expect(await screen.findByText('12%')).toBeInTheDocument()
        expect(await screen.findByText('28')).toBeInTheDocument()

        api.getDashboardStats.mockResolvedValue({ agents: { active: 29 }, workflows: { total: 3 } })
        fireEvent.click(screen.getByLabelText('Refresh'))
        expect(await screen.findByText('29')).toBeInTheDocument()
        expect(screen.getByText('CPU Usage')).toBeVisible()
    })

    it('shows a dash for what could not be read', async () => {
        api.getHealthStatus.mockRejectedValue(new Error('down'))
        renderWithProviders(<MonitoringExplorer />)
        expect(await screen.findByText('28')).toBeInTheDocument()
        expect(screen.getAllByText('-')).toHaveLength(2)
    })
})
