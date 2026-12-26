// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { renderWithProviders } from '../test/render'
import type { Role, User } from '../api/users'

const api = vi.hoisted(() => ({
    getUsers: vi.fn(),
    createUser: vi.fn(),
    updateUser: vi.fn(),
    deleteUser: vi.fn(),
    getRoles: vi.fn(),
    getUserRoles: vi.fn(),
    createRole: vi.fn(),
    updateRole: vi.fn(),
    deleteRole: vi.fn(),
    getPermissions: vi.fn(),
}))
vi.mock('../api/users', () => api)

import UserManagementWorkspace from './UserManagementWorkspace'

const user = (overrides: Partial<User>) => ({
    id: 'u1', email: 'ada@example.com', full_name: 'Ada', status: 'active', is_active: true, is_system_admin: false,
    created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-01T10:00:00Z', ...overrides,
}) as User
const role = (id: string, name: string) => ({ id, name, description: `${name} role`, permissions: [] }) as unknown as Role
const refused = (detail: string) => ({ response: { status: 400, data: { detail } } })
const type = (scope: ReturnType<typeof within>, label: string, value: string) =>
    fireEvent.change(scope.getByLabelText(label), { target: { value } })

const pick = async (scope: ReturnType<typeof within>, select: string, option: RegExp) => {
    fireEvent.mouseDown(scope.getByRole('combobox', { name: new RegExp(select) }))
    fireEvent.click(await screen.findByRole('option', { name: option }))
}

const openEdit = async (name: string) => {
    renderWithProviders(<UserManagementWorkspace />)
    fireEvent.click(await screen.findByText(name))
    return within(screen.getByRole('dialog'))
}

const openMenu = async (name: string) => {
    fireEvent.click(await screen.findByLabelText(`Actions for ${name}`))
    return within(screen.getByRole('menu'))
}

beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getUsers.mockResolvedValue([
        user({}),
        user({ id: 'u2', email: 'bo@example.com', full_name: 'Bo', status: 'suspended', is_active: false }),
        user({ id: 'u3', email: 'cy@example.com', full_name: 'Cy', is_system_admin: true }),
    ])
    api.getRoles.mockResolvedValue([role('r1', 'reader'), role('r2', 'editor')])
    api.getUserRoles.mockResolvedValue([role('r1', 'reader')])
    api.getPermissions.mockResolvedValue([])
})

describe('UserManagementWorkspace list', () => {
    it('lists every user, suspended ones too', async () => {
        renderWithProviders(<UserManagementWorkspace />)
        expect(await screen.findByText('Users (3)')).toBeInTheDocument()
        expect(screen.getByText('Bo')).toBeInTheDocument()
        expect(screen.getByText('suspended')).toBeInTheDocument()
    })

    it('searches by name and email, and says when nothing matches in either view', async () => {
        renderWithProviders(<UserManagementWorkspace />)
        await screen.findByText('Users (3)')
        const search = screen.getByPlaceholderText('Search users...')
        fireEvent.change(search, { target: { value: 'BO@' } })
        expect(screen.getByText('Users (1)')).toBeInTheDocument()

        fireEvent.change(search, { target: { value: 'nobody' } })
        expect(screen.getByText('No users found')).toBeInTheDocument()
        fireEvent.click(screen.getByLabelText('List view'))
        expect(screen.getByText('No users found')).toBeInTheDocument()
    })

    it('shows why the users could not be loaded', async () => {
        api.getUsers.mockRejectedValue(refused('Admin access required'))
        renderWithProviders(<UserManagementWorkspace />)
        expect(await screen.findByText('Admin access required')).toBeInTheDocument()
        expect(screen.queryByText('No users found')).not.toBeInTheDocument()
    })
})

describe('UserManagementWorkspace editing', () => {
    it('shows the roles a user has and keeps them when something else is saved', async () => {
        api.updateUser.mockResolvedValue(user({}))
        const dialog = await openEdit('Ada')
        expect(await dialog.findByText('reader')).toBeInTheDocument()

        type(dialog, 'Full Name', 'Ada L')
        fireEvent.click(dialog.getByRole('button', { name: 'Save' }))

        await waitFor(() => expect(api.updateUser).toHaveBeenCalled())
        // role_ids replaces the user's roles: it used to be sent empty here.
        expect(api.updateUser).toHaveBeenCalledWith('u1', {
            full_name: 'Ada L', email: 'ada@example.com', status: 'active', is_active: true,
        })
    })

    it('adds a role to the ones the user has', async () => {
        api.updateUser.mockResolvedValue(user({}))
        const dialog = await openEdit('Ada')
        await dialog.findByText('reader')
        await pick(dialog, 'Roles', /editor/)
        fireEvent.click(dialog.getByRole('button', { name: 'Save', hidden: true }))

        await waitFor(() => expect(api.updateUser).toHaveBeenCalled())
        expect(api.updateUser.mock.calls[0][1].role_ids).toEqual(['r1', 'r2'])
    })

    it('cannot change roles that could not be loaded', async () => {
        api.getUserRoles.mockRejectedValue(new Error('down'))
        const dialog = await openEdit('Ada')
        expect(await dialog.findByText(/Saving leaves the roles of this user as they are/)).toBeInTheDocument()
        expect(dialog.getByRole('combobox', { name: /Roles/ })).toHaveAttribute('aria-disabled', 'true')
    })

    it('turns sign-in off with a suspension', async () => {
        api.updateUser.mockResolvedValue(user({}))
        const dialog = await openEdit('Ada')
        await pick(dialog, 'Status', /Suspended/)
        fireEvent.click(dialog.getByRole('button', { name: 'Save', hidden: true }))
        await waitFor(() => expect(api.updateUser).toHaveBeenCalled())
        expect(api.updateUser.mock.calls[0][1]).toMatchObject({ status: 'suspended', is_active: false })
    })

    it('keeps the form open with the reason when saving is refused', async () => {
        api.updateUser.mockRejectedValue(refused('User with email bo@example.com already exists'))
        const dialog = await openEdit('Ada')
        type(dialog, 'Email', 'bo@example.com')
        fireEvent.click(dialog.getByRole('button', { name: 'Save' }))
        expect(await dialog.findByText('User with email bo@example.com already exists')).toBeInTheDocument()
    })
})

describe('UserManagementWorkspace menu', () => {
    it('activates a suspended user fully', async () => {
        api.updateUser.mockResolvedValue(user({}))
        renderWithProviders(<UserManagementWorkspace />)
        const menu = await openMenu('Bo')
        fireEvent.click(menu.getByText('Activate'))
        await waitFor(() => expect(api.updateUser).toHaveBeenCalledWith('u2', { status: 'active', is_active: true }))
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    it('shows why a user could not be deleted', async () => {
        const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
        api.deleteUser.mockRejectedValue(refused('Cannot delete your own account'))
        renderWithProviders(<UserManagementWorkspace />)
        fireEvent.click((await openMenu('Cy')).getByText('Delete'))
        expect(await screen.findByText('Cannot delete your own account')).toBeInTheDocument()
        confirm.mockRestore()
    })
})

describe('UserManagementWorkspace creating', () => {
    const openCreate = async () => {
        renderWithProviders(<UserManagementWorkspace />)
        fireEvent.click(await screen.findByRole('button', { name: 'Create User' }))
        const dialog = within(screen.getByRole('dialog'))
        type(dialog, 'Email', 'dee@example.com')
        type(dialog, 'Full Name', 'Dee')
        type(dialog, 'Password', 'example-password-1')
        return dialog
    }

    it('creates a user with the picked role', async () => {
        api.createUser.mockResolvedValue({})
        const dialog = await openCreate()
        await pick(dialog, 'Roles', /editor/)
        fireEvent.click(dialog.getByRole('button', { name: 'Create', hidden: true }))
        await waitFor(() => expect(api.createUser).toHaveBeenCalled())
        expect(api.createUser.mock.calls[0][0]).toEqual({
            email: 'dee@example.com', full_name: 'Dee', password: 'example-password-1', status: 'active', role_ids: ['r2'],
        })
    })

    it('shows a validation error from the server', async () => {
        api.createUser.mockRejectedValue({ response: { status: 422, data: { detail: [{ msg: 'Password must contain a digit' }] } } })
        const dialog = await openCreate()
        fireEvent.click(dialog.getByRole('button', { name: 'Create' }))
        expect(await dialog.findByText('Password must contain a digit')).toBeInTheDocument()
    })

    it('offers no made-up roles when they cannot be loaded', async () => {
        api.getRoles.mockRejectedValue(new Error('down'))
        const dialog = await openCreate()
        expect(await dialog.findByText(/The roles could not be loaded/)).toBeInTheDocument()
        fireEvent.mouseDown(dialog.getByRole('combobox', { name: /Roles/ }))
        expect(screen.queryByRole('option')).not.toBeInTheDocument()
    })
})

describe('UserManagementWorkspace roles tab', () => {
    it('opens role management', async () => {
        renderWithProviders(<UserManagementWorkspace />)
        fireEvent.click(await screen.findByRole('tab', { name: 'Roles' }))
        expect(await screen.findByText('Role Management')).toBeInTheDocument()
        expect(screen.getByText('editor')).toBeInTheDocument()
    })
})
