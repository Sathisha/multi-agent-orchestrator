// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { renderWithProviders } from '../test/render'
import { signInWith } from '../test/auth'
import type { Tool } from '../api/tools'

const api = vi.hoisted(() => ({ getTool: vi.fn(), updateTool: vi.fn(), executeTool: vi.fn() }))
vi.mock('../api/tools', () => api)
vi.mock('../context/AuthContext', async () => (await import('../test/auth')).authContextMock)

import ToolDetailWorkspace from './ToolDetailWorkspace'

const tool = {
    id: 't1', name: 'adder', description: 'Adds numbers', tool_type: 'custom', status: 'active', usage_count: 3,
    version: '1.0.0', code: 'def execute(i): ...', entry_point: 'execute', input_schema: { type: 'object' },
    output_schema: {}, timeout_seconds: 30, allowed_hosts: [], secret_names: [], network_access: false,
    requires_approval: false, created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-01T10:00:00Z',
} as unknown as Tool

const renderScreen = () => renderWithProviders(
    <Routes><Route path="/tools/:toolId" element={<ToolDetailWorkspace />} /></Routes>,
    { route: '/tools/t1' },
)

const edit = async () => {
    const rendered = renderScreen()
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Tool' }))
    return rendered
}

const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getTool.mockResolvedValue(tool)
    signInWith(['agent.view', 'agent.execute', 'system.configure'])
})

describe('ToolDetailWorkspace', () => {
    it('shows the tool, without Edit for users who may not change it', async () => {
        signInWith(['agent.view'])
        renderScreen()
        expect(await screen.findByRole('heading', { name: 'adder' })).toBeInTheDocument()
        expect(screen.getByText('30 seconds')).toBeInTheDocument()
        expect(screen.queryByRole('button', { name: 'Edit Tool' })).not.toBeInTheDocument()
    })

    it('says so when the tool is gone', async () => {
        api.getTool.mockRejectedValue({ response: { status: 404, data: { detail: 'Tool not found' } } })
        renderScreen()
        expect(await screen.findByText('Tool not found')).toBeInTheDocument()
    })

    it('saves only the changes, so unchanged code keeps the tool active', async () => {
        api.updateTool.mockResolvedValue({ ...tool, timeout_seconds: 45 })
        await edit()
        type('Timeout Seconds', '45')
        fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

        await waitFor(() => expect(api.updateTool).toHaveBeenCalled())
        const [id, request] = api.updateTool.mock.calls[0]
        expect(id).toBe('t1')
        expect(request).toMatchObject({ timeout_seconds: 45 })
        expect(request).not.toHaveProperty('code')
        expect(await screen.findByText('45 seconds')).toBeInTheDocument()
    })

    it('keeps half-typed JSON and blocks saving until it is valid', async () => {
        await edit()
        type('Input Schema', '{"type": "obj')
        expect(screen.getByLabelText('Input Schema')).toHaveValue('{"type": "obj')
        expect(screen.getByText('Not valid JSON')).toBeInTheDocument()
        expect(screen.getByRole('button', { name: 'Save Changes' })).toBeDisabled()
    })

    it('does not lose edits when the tool is loaded again', async () => {
        const { queryClient } = await edit()
        type('Description', 'My draft')
        api.getTool.mockResolvedValue({ ...tool, usage_count: 4 })
        await act(() => queryClient.invalidateQueries({ queryKey: ['tool', 't1'] }))

        expect(await screen.findByText('Used 4 times')).toBeInTheDocument()
        expect(screen.getByLabelText('Description')).toHaveValue('My draft')
    })

    it('drops the changes on Cancel', async () => {
        await edit()
        type('Description', 'My draft')
        fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
        fireEvent.click(screen.getByRole('button', { name: 'Edit Tool' }))
        expect(screen.getByLabelText('Description')).toHaveValue('Adds numbers')
    })

    it('shows a refused save on the Code tab too', async () => {
        api.updateTool.mockRejectedValue({ response: { status: 400, data: { detail: 'Code is not valid' } } })
        await edit()
        fireEvent.click(screen.getByRole('tab', { name: 'Code' }))
        type('Code', 'def nope(')
        fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))
        expect(await screen.findByText('Code is not valid')).toBeInTheDocument()
        expect(screen.getByLabelText('Code')).toHaveValue('def nope(')
    })

    it('shows a run that failed as failed', async () => {
        api.executeTool.mockResolvedValue({ status: 'error', error: 'boom' })
        renderScreen()
        fireEvent.click(await screen.findByRole('tab', { name: 'Test' }))
        fireEvent.click(screen.getByRole('button', { name: 'Execute Test' }))
        expect(await screen.findByText('Execution failed')).toBeInTheDocument()
        expect(screen.getByText('boom')).toBeInTheDocument()
    })
})
