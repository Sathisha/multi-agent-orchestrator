// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { renderWithProviders } from '../test/render'
import { signInWith } from '../test/auth'
import type { Tool } from '../api/tools'

const api = vi.hoisted(() => ({
    getTools: vi.fn(),
    createTool: vi.fn(),
    updateTool: vi.fn(),
    deleteTool: vi.fn(),
    executeTool: vi.fn(),
}))
vi.mock('../api/tools', () => api)
vi.mock('../context/AuthContext', async () => (await import('../test/auth')).authContextMock)

import ToolsWorkspace from './ToolsWorkspace'

const tool = (overrides: Partial<Tool> = {}) => ({
    id: 't1', name: 'adder', description: 'Adds numbers', tool_type: 'custom', status: 'active', usage_count: 3,
    code: 'def execute(i): ...', entry_point: 'execute', input_schema: {}, output_schema: {}, timeout_seconds: 30,
    ...overrides,
}) as unknown as Tool

const refused = (detail: string) => ({ response: { status: 400, data: { detail } } })

const renderScreen = () => renderWithProviders(
    <Routes>
        <Route path="/tools" element={<ToolsWorkspace />} />
        <Route path="/tools/:id" element={<div>Tool page</div>} />
        <Route path="/mcp" element={<div>MCP page</div>} />
    </Routes>,
    { route: '/tools' },
)

const type = (scope: ReturnType<typeof within>, label: string, value: string) =>
    fireEvent.change(scope.getByLabelText(label), { target: { value } })

beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getTools.mockResolvedValue([tool()])
    signInWith(['agent.view', 'agent.execute', 'system.configure'])
})

describe('ToolsWorkspace', () => {
    it('lists the tools and opens one when its card is clicked', async () => {
        renderScreen()
        fireEvent.click(await screen.findByText('adder'))
        expect(screen.getByText('Tool page')).toBeInTheDocument()
    })

    it('says why the list is missing when it cannot be loaded', async () => {
        api.getTools.mockRejectedValue(refused('Failed to list tools'))
        renderScreen()
        expect(await screen.findByText('Failed to list tools')).toBeInTheDocument()
    })

    it('offers only what the user may do', async () => {
        signInWith(['agent.view'])
        renderScreen()
        await screen.findByText('adder')

        expect(screen.queryByRole('button', { name: 'Create Tool' })).not.toBeInTheDocument()
        expect(screen.queryByLabelText('Edit adder')).not.toBeInTheDocument()
        expect(screen.queryByLabelText('Test adder')).not.toBeInTheDocument()
        // The card itself used to open the create form for everyone.
        fireEvent.click(screen.getByText('Custom Tool Editor'))
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    it('opens the MCP servers page', async () => {
        renderScreen()
        fireEvent.click(await screen.findByRole('button', { name: 'Manage Servers' }))
        expect(screen.getByText('MCP page')).toBeInTheDocument()
    })

    it('creates a tool with working starter code', async () => {
        api.createTool.mockResolvedValue(tool())
        renderScreen()
        fireEvent.click(await screen.findByRole('button', { name: 'Create Tool' }))
        const dialog = within(screen.getByRole('dialog'))
        expect(dialog.getByRole('button', { name: 'Create' })).toBeDisabled()

        type(dialog, 'Name', 'greeter')
        type(dialog, 'Input Schema (JSON)', '{"type": "object"}')
        fireEvent.click(dialog.getByRole('button', { name: 'Create' }))

        await waitFor(() => expect(api.createTool).toHaveBeenCalled())
        expect(api.createTool.mock.calls[0][0]).toMatchObject({
            name: 'greeter',
            tool_type: 'custom',
            code: 'def execute(inputs, context=None):\n    return {"result": "Hello World"}',
            input_schema: { type: 'object' },
            timeout_seconds: 60,
        })
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    })

    it('keeps half-typed JSON and blocks saving until it is valid', async () => {
        renderScreen()
        fireEvent.click(await screen.findByLabelText('Edit adder'))
        const dialog = within(screen.getByRole('dialog'))

        type(dialog, 'Input Schema (JSON)', '{"type": ')

        expect(dialog.getByLabelText('Input Schema (JSON)')).toHaveValue('{"type": ')
        expect(dialog.getByText('Not valid JSON')).toBeInTheDocument()
        expect(dialog.getByRole('button', { name: 'Save' })).toBeDisabled()
    })

    it('edits a tool from its card and sends only the change', async () => {
        api.updateTool.mockResolvedValue(tool({ description: 'Adds two numbers' }))
        renderScreen()
        fireEvent.click(await screen.findByLabelText('Edit adder'))
        expect(screen.queryByText('Tool page')).not.toBeInTheDocument()
        const dialog = within(screen.getByRole('dialog'))
        type(dialog, 'Description', 'Adds two numbers')
        fireEvent.click(dialog.getByRole('button', { name: 'Save' }))

        await waitFor(() => expect(api.updateTool).toHaveBeenCalledWith('t1', { description: 'Adds two numbers' }))
    })

    it('keeps the form open with the reason when the server refuses it', async () => {
        api.createTool.mockRejectedValue(refused("Tool with name 'adder' already exists"))
        renderScreen()
        fireEvent.click(await screen.findByRole('button', { name: 'Create Tool' }))
        const dialog = within(screen.getByRole('dialog'))
        type(dialog, 'Name', 'adder')
        fireEvent.click(dialog.getByRole('button', { name: 'Create' }))

        expect(await dialog.findByText("Tool with name 'adder' already exists")).toBeInTheDocument()
        expect(dialog.getByLabelText('Name')).toHaveValue('adder')
    })

    it('deletes a tool after a confirmation, and says when it could not', async () => {
        const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValue(true)
        api.deleteTool.mockRejectedValue(refused('Tool not found'))
        renderScreen()

        fireEvent.click(await screen.findByLabelText('Delete adder'))
        expect(api.deleteTool).not.toHaveBeenCalled()
        fireEvent.click(screen.getByLabelText('Delete adder'))

        expect(await screen.findByText('Tool not found')).toBeInTheDocument()
        expect(api.deleteTool.mock.calls[0][0]).toBe('t1')
        confirm.mockRestore()
    })

    it('tests a tool with the typed inputs', async () => {
        api.executeTool.mockResolvedValue({ status: 'success', outputs: { sum: 3 } })
        renderScreen()
        fireEvent.click(await screen.findByLabelText('Test adder'))
        const dialog = within(screen.getByRole('dialog'))
        type(dialog, 'Inputs (JSON)', '{"a": 1, "b": 2}')
        fireEvent.click(dialog.getByRole('button', { name: 'Execute Test' }))

        expect(await dialog.findByText(/Execution Successful/)).toBeInTheDocument()
        expect(dialog.getByText(/"sum": 3/)).toBeInTheDocument()
        expect(api.executeTool).toHaveBeenCalledWith('t1', { a: 1, b: 2 }, {}, 30)
    })

    it('shows a run that failed as failed', async () => {
        api.executeTool.mockResolvedValue({ status: 'error', error: 'ZeroDivisionError' })
        renderScreen()
        fireEvent.click(await screen.findByLabelText('Test adder'))
        const dialog = within(screen.getByRole('dialog'))
        fireEvent.click(dialog.getByRole('button', { name: 'Execute Test' }))

        expect(await dialog.findByText('Execution failed')).toBeInTheDocument()
        expect(dialog.getByText('ZeroDivisionError')).toBeInTheDocument()
        expect(dialog.queryByText(/Execution Successful/)).not.toBeInTheDocument()
    })
})
