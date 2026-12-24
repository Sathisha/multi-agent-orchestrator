// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { renderWithProviders } from '../test/render'
import type { Role } from '../api/users'

const api = vi.hoisted(() => ({
    getRoles: vi.fn(),
    createRole: vi.fn(),
    updateRole: vi.fn(),
    deleteRole: vi.fn(),
    getPermissions: vi.fn(),
}))
vi.mock('../api/users', () => api)

import RoleManagementTab from './RoleManagementTab'

const permission = (name: string) => {
    const [resource, action] = name.split('.')
    return { id: name, name, resource, action, description: null, created_at: '2026-12-01T10:00:00Z' }
}
const role = (overrides: Partial<Role>) => ({
    id: 'r1', name: 'reviewer', description: 'Reviews', is_system_role: false, permissions: [permission('agent.view')], ...overrides,
}) as unknown as Role
const refused = (detail: string) => ({ response: { status: 400, data: { detail } } })
const dialog = () => within(screen.getByRole('dialog'))
const type = (label: string, value: string) => fireEvent.change(dialog().getByLabelText(label), { target: { value } })

beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getRoles.mockResolvedValue([role({}), role({ id: 'r2', name: 'standard_user', description: 'Built in', is_system_role: true })])
    api.getPermissions.mockResolvedValue(['agent.view', 'agent.execute', 'workflow.view'].map(permission))
})

describe('RoleManagementTab', () => {
    it('creates a role with the ticked permissions', async () => {
        api.createRole.mockResolvedValue(role({}))
        renderWithProviders(<RoleManagementTab />)
        fireEvent.click(await screen.findByRole('button', { name: 'Create Role' }))
        type('Role Name', 'runner')
        type('Description', 'Runs agents')
        fireEvent.click(dialog().getAllByLabelText('Select All')[0])
        fireEvent.click(dialog().getByLabelText('agent.view'))
        fireEvent.click(dialog().getByRole('button', { name: 'Create' }))

        await waitFor(() => expect(api.createRole).toHaveBeenCalled())
        expect(api.createRole.mock.calls[0][0]).toEqual({ name: 'runner', description: 'Runs agents', permissions: ['agent.execute'] })
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    })

    it('starts editing from the permissions the role has', async () => {
        api.updateRole.mockResolvedValue(role({}))
        renderWithProviders(<RoleManagementTab />)
        fireEvent.click(await screen.findByText('reviewer'))
        expect(dialog().getByLabelText('agent.view')).toBeChecked()
        fireEvent.click(dialog().getByLabelText('workflow.view'))
        fireEvent.click(dialog().getByRole('button', { name: 'Save' }))

        await waitFor(() => expect(api.updateRole).toHaveBeenCalledWith('r1', {
            name: 'reviewer', description: 'Reviews', permissions: ['agent.view', 'workflow.view'],
        }))
    })

    it('saves a system role without its name, which the server refuses', async () => {
        api.updateRole.mockResolvedValue(role({}))
        renderWithProviders(<RoleManagementTab />)
        fireEvent.click(await screen.findByText('standard_user'))
        expect(dialog().getByLabelText('Role Name')).toBeDisabled()
        fireEvent.click(dialog().getByRole('button', { name: 'Save' }))

        await waitFor(() => expect(api.updateRole).toHaveBeenCalledWith('r2', { description: 'Built in', permissions: ['agent.view'] }))
    })

    it('starts a new role empty after another one was edited', async () => {
        renderWithProviders(<RoleManagementTab />)
        fireEvent.click(await screen.findByText('standard_user'))
        fireEvent.click(dialog().getByRole('button', { name: 'Cancel' }))
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
        fireEvent.click(screen.getByRole('button', { name: 'Create Role' }))
        expect(dialog().getByLabelText('Role Name')).toHaveValue('')
        expect(dialog().getByLabelText('Role Name')).toBeEnabled()
        expect(dialog().getByLabelText('agent.view')).not.toBeChecked()
    })

    it('offers Delete for custom roles only, and shows a refusal', async () => {
        const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
        api.deleteRole.mockRejectedValue(refused('Role not found'))
        renderWithProviders(<RoleManagementTab />)

        fireEvent.click(await screen.findByLabelText('Actions for standard_user'))
        expect(screen.queryByText('Delete')).not.toBeInTheDocument()
        fireEvent.click(screen.getByLabelText('Actions for reviewer'))
        fireEvent.click(await screen.findByText('Delete'))
        expect(await screen.findByText('Role not found')).toBeInTheDocument()
        expect(api.deleteRole.mock.calls[0][0]).toBe('r1')
        confirm.mockRestore()
    })

    it('keeps the form open with the reason when saving is refused', async () => {
        api.updateRole.mockRejectedValue(refused('Role exists'))
        renderWithProviders(<RoleManagementTab />)
        fireEvent.click(await screen.findByText('reviewer'))
        fireEvent.click(dialog().getByRole('button', { name: 'Save' }))
        expect(await dialog().findByText('Role exists')).toBeInTheDocument()
    })
})
