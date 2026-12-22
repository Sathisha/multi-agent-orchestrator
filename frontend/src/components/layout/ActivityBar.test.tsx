// @vitest-environment jsdom
import React from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { renderWithProviders } from '../../test/render'
import { allows, UserAccess } from '../../auth/permissions'

let access: UserAccess | null = null

vi.mock('../../context/AuthContext', () => ({
    useAuth: () => ({
        isAuthenticated: access !== null,
        access,
        hasPermission: (p: string) => allows(access, p),
        hasRole: (r: string) => !!access?.roles.includes(r),
        isSuperAdmin: () => !!access?.isSystemAdmin,
    }),
}))

const listToolApprovals = vi.hoisted(() => vi.fn())
vi.mock('../../api/toolApprovals', () => ({ listToolApprovals }))

import ActivityBar from './ActivityBar'
import { APPROVALS_QUERY_KEY } from '../../hooks/usePendingApprovals'
import RequirePermission from '../../routes/RequirePermission'

const navLabels = () =>
    Array.from(document.querySelectorAll('[aria-label]')).map(el => el.getAttribute('aria-label'))

const renderBar = () =>
    renderWithProviders(<ActivityBar onViewChange={() => {}} onToggleSidePanel={() => {}} />)

beforeEach(() => {
    listToolApprovals.mockReset()
    listToolApprovals.mockResolvedValue({ items: [], total: 0 })
})

afterEach(() => {
    cleanup()
    access = null
})

describe('ActivityBar', () => {
    it('hides admin pages from a read-only user', () => {
        access = { isSystemAdmin: false, roles: ['view_user'], permissions: ['agent.view', 'workflow.view'] }
        renderBar()
        const labels = navLabels()
        expect(labels).toEqual(expect.arrayContaining(['Agents', 'Workflows', 'Tools', 'Chat']))
        expect(labels).not.toContain('Monitoring')
        expect(labels).not.toContain('Vision Test')
        expect(labels).not.toContain('Users')
        expect(labels).not.toContain('Approvals')
    })

    it('shows tool approvals to holders of tool.approve', () => {
        access = { isSystemAdmin: false, roles: ['service_user'], permissions: ['agent.view', 'tool.approve'] }
        renderBar()
        expect(navLabels()).toContain('Approvals')
    })

    it('shows a reviewer how many approvals are waiting', async () => {
        access = { isSystemAdmin: false, roles: ['service_user'], permissions: ['tool.approve'] }
        listToolApprovals.mockResolvedValue({ items: [], total: 3 })
        renderBar()
        expect(await screen.findByLabelText('Approvals (3 waiting)')).toHaveTextContent('3')
        expect(listToolApprovals).toHaveBeenCalledWith('pending', 1)
    })

    it('drops the count once the approvals are decided', async () => {
        access = { isSystemAdmin: false, roles: ['service_user'], permissions: ['tool.approve'] }
        listToolApprovals.mockResolvedValueOnce({ items: [], total: 1 })
        const { queryClient } = renderBar()
        await screen.findByLabelText('Approvals (1 waiting)')
        // What the Approvals page does after a decision.
        queryClient.invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
        await waitFor(() => expect(navLabels()).toContain('Approvals'))
    })

    it('does not ask for approvals on behalf of users who cannot decide', () => {
        access = { isSystemAdmin: false, roles: ['view_user'], permissions: ['agent.view'] }
        renderBar()
        expect(listToolApprovals).not.toHaveBeenCalled()
    })

    it('shows everything to a system admin', () => {
        access = { isSystemAdmin: true, roles: [], permissions: [] }
        renderBar()
        expect(navLabels()).toEqual(expect.arrayContaining(['Monitoring', 'Vision Test', 'Users']))
    })
})

describe('RequirePermission', () => {
    const renderAt = () =>
        render(
            <MemoryRouter initialEntries={['/monitoring']}>
                <Routes>
                    <Route element={<RequirePermission permission="system.configure" />}>
                        <Route path="/monitoring" element={<div>monitoring page</div>} />
                    </Route>
                </Routes>
            </MemoryRouter>
        )

    it('shows access denied without the permission', () => {
        access = { isSystemAdmin: false, roles: ['standard_user'], permissions: ['agent.view'] }
        renderAt()
        expect(screen.queryByText('monitoring page')).toBeNull()
        expect(screen.getByText("You don't have access to this page")).toBeTruthy()
    })

    it('renders the page with the permission', () => {
        access = { isSystemAdmin: false, roles: ['custom'], permissions: ['system.configure'] }
        renderAt()
        expect(screen.getByText('monitoring page')).toBeTruthy()
    })
})
