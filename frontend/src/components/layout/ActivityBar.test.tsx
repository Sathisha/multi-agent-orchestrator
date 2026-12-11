// @vitest-environment jsdom
import React from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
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

import ActivityBar from './ActivityBar'
import RequirePermission from '../../routes/RequirePermission'

const navLabels = () =>
    Array.from(document.querySelectorAll('[aria-label]')).map(el => el.getAttribute('aria-label'))

const renderBar = () =>
    render(
        <MemoryRouter>
            <ActivityBar onViewChange={() => {}} onToggleSidePanel={() => {}} />
        </MemoryRouter>
    )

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
        expect(labels).not.toContain('Tool Approvals')
    })

    it('shows tool approvals to holders of tool.approve', () => {
        access = { isSystemAdmin: false, roles: ['service_user'], permissions: ['agent.view', 'tool.approve'] }
        renderBar()
        expect(navLabels()).toContain('Tool Approvals')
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
