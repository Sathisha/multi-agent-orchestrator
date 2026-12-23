// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { useLocation } from 'react-router-dom'
import { renderWithProviders } from '../../test/render'
import { signInWith } from '../../test/auth'

const getTools = vi.hoisted(() => vi.fn())
const listServers = vi.hoisted(() => vi.fn())
vi.mock('../../api/tools', () => ({ getTools }))
vi.mock('../../api/mcp', () => ({ mcpApi: { listServers } }))
vi.mock('../../context/AuthContext', async () => (await import('../../test/auth')).authContextMock)

import ToolsExplorer from './ToolsExplorer'

const Path = () => <output>{useLocation().pathname}</output>
const renderExplorer = () => renderWithProviders(<><ToolsExplorer /><Path /></>)

beforeEach(() => {
    getTools.mockReset().mockResolvedValue([
        { id: 't1', name: 'adder', tool_type: 'custom', status: 'active' },
        { id: 't2', name: 'remote', tool_type: 'mcp_server', status: 'active' },
    ])
    listServers.mockReset().mockResolvedValue([{ id: 's1', name: 'files', status: 'connected' }])
    signInWith(['agent.view', 'system.configure'])
})

describe('ToolsExplorer', () => {
    it('opens a tool, a server and the pages behind the + buttons', async () => {
        renderExplorer()
        fireEvent.click(await screen.findByText('adder'))
        expect(screen.getByRole('status')).toHaveTextContent('/tools/t1')
        fireEvent.click(await screen.findByText('files'))
        expect(screen.getByRole('status')).toHaveTextContent('/mcp/s1')
        fireEvent.click(screen.getByLabelText('Open tools'))
        expect(screen.getByRole('status')).toHaveTextContent('/tools')
        fireEvent.click(screen.getByLabelText('Open MCP servers'))
        expect(screen.getByRole('status')).toHaveTextContent('/mcp')
    })

    it('counts custom tools apart from MCP tools', async () => {
        renderExplorer()
        expect(await screen.findByText('Custom Tools (1)')).toBeInTheDocument()
        expect(screen.queryByText('remote')).not.toBeInTheDocument()
    })

    it('follows changes made on the tools screen', async () => {
        const { queryClient } = renderExplorer()
        await screen.findByText('adder')
        getTools.mockResolvedValue([])
        await queryClient.invalidateQueries({ queryKey: ['tools'] })
        expect(await screen.findByText('No custom tools found')).toBeInTheDocument()
    })

    it('still lists tools when the servers cannot be loaded', async () => {
        listServers.mockRejectedValue(new Error('down'))
        renderExplorer()
        expect(await screen.findByText('adder')).toBeInTheDocument()
    })
})
