// @vitest-environment jsdom
// The workflow editor with the real canvas: what is on screen is what gets saved.
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'

import { mockReactFlowLayout } from '../test/reactFlow'
import { renderWithProviders } from '../test/render'
import { getChain, updateChain } from '../api/chains'
import ChainDetailWorkspace from './ChainDetailWorkspace'

vi.mock('../api/chains', () => ({
    getChain: vi.fn(),
    updateChain: vi.fn(),
    validateChain: vi.fn(),
    getChainExecutions: vi.fn().mockResolvedValue([]),
    getExecutionStatus: vi.fn(),
}))
vi.mock('../api/agents', () => ({
    getAgents: vi.fn().mockResolvedValue([
        { id: 'agent-1', name: 'Writer' },
        { id: 'agent-2', name: 'Editor' },
    ]),
}))
vi.mock('../hooks/usePermissions', () => ({ usePermissions: () => ({ hasPermission: () => true }) }))
vi.mock('../components/PermissionGuard', () => ({
    default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))
vi.mock('../components/chain/TestWorkflowModal', () => ({ default: () => null }))
vi.mock('../components/chain/UseAsApiModal', () => ({ default: () => null }))

mockReactFlowLayout()

const node = (id: string, label: string, y: number, extra = {}) => ({
    node_id: id, node_type: 'agent', agent_id: 'agent-1', label, position_x: 100, position_y: y, config: {}, ...extra,
})
const edge = (id: string, source: string, target: string, extra = {}) => ({
    edge_id: id, source_node_id: source, target_node_id: target, label: null, condition: {}, ...extra,
})
const refundRule = { rules: [{ field: 'data.category', operator: 'eq', value: 'refund' }] }

const chain = {
    id: 'c1', name: 'Support', description: '', status: 'active', max_cost_usd: null,
    nodes: [
        node('n1', 'Classify', 0, { config: { model_name: 'some-model', timeout: 90, retryAttempts: 2 } }),
        node('n2', 'Refund', 100),
        node('n3', 'Sign-off', 200, { node_type: 'approval', agent_id: null, config: { on_reject: 'continue', timeout_hours: 4 } }),
    ],
    edges: [
        edge('e1', 'n1', 'n2', { label: 'refund', condition: refundRule }),
        edge('e2', 'n2', 'n3'),
    ],
}

const openEditor = async () => {
    const view = renderWithProviders(
        <Routes><Route path="/chains/:chainId" element={<ChainDetailWorkspace />} /></Routes>,
        { route: '/chains/c1' },
    )
    await screen.findByText('Classify')
    const { container } = view
    await waitFor(() => expect(container.querySelectorAll('.react-flow__edge')).toHaveLength(2))
    const nodeBox = (id: string) => container.querySelector(`.react-flow__node[data-id="${id}"]`) as HTMLElement
    return {
        nodeBox,
        edges: () => container.querySelectorAll('.react-flow__edge'),
        edgePath: (id: string) => screen.getByTestId(`rf__edge-${id}`),
        // By keyboard: a mouse click selects through d3-drag, which needs real layout
        selectStep: (id: string) => {
            fireEvent.keyDown(nodeBox(id), { key: 'Enter' })
            fireEvent.keyUp(nodeBox(id), { key: 'Enter' })
        },
        connect: (from: string, to: string) => {
            fireEvent.click(nodeBox(from).querySelector('.react-flow__handle.source')!)
            fireEvent.click(nodeBox(to).querySelector('.react-flow__handle.target')!)
        },
    }
}

/** Presses Save Chain and returns the workflow that was sent. */
const save = async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Save Chain' }))
    await waitFor(() => expect(updateChain).toHaveBeenCalled())
    return vi.mocked(updateChain).mock.calls[0][1] as { nodes: any[]; edges: any[] }
}

// The canvas once handed older versions of the graph back on a timer, so a lost edit
// only showed a moment later.
const settle = () => new Promise(resolve => setTimeout(resolve, 30))

beforeEach(() => {
    vi.mocked(getChain).mockReset().mockResolvedValue(chain as any)
    vi.mocked(updateChain).mockReset().mockResolvedValue(chain as any)
    vi.stubGlobal('alert', vi.fn())
})

describe('workflow editor', () => {
    it('saves an unchanged workflow without losing any setting', async () => {
        await openEditor()
        const saved = await save()
        expect(saved.nodes).toMatchObject(chain.nodes)
        expect(saved.edges).toEqual([
            { ...chain.edges[0] },
            { ...chain.edges[1], label: undefined },
        ])
    })

    it('saves a condition set on a connection', async () => {
        const editor = await openEditor()
        fireEvent.click(editor.edgePath('e2'))
        const dialog = await screen.findByRole('dialog')
        fireEvent.change(within(dialog).getByLabelText(/Label/), { target: { value: 'approved' } })
        fireEvent.change(within(dialog).getByLabelText('Field'), { target: { value: 'status' } })
        fireEvent.change(within(dialog).getByLabelText('Value'), { target: { value: 'ok' } })
        fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

        const { edges } = await save()
        expect(edges[0].condition).toEqual(refundRule)
        expect(edges[1]).toMatchObject({
            label: 'approved',
            condition: { rules: [{ field: 'status', operator: 'contains', value: 'ok' }] },
        })
    })

    it('saves a step\'s settings and keeps those the panel does not show', async () => {
        const editor = await openEditor()
        fireEvent.click(editor.nodeBox('n1'))
        fireEvent.change(await screen.findByLabelText('Label'), { target: { value: 'Sort tickets' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save & Close' }))
        await settle()

        const { nodes } = await save()
        expect(nodes[0]).toMatchObject({
            label: 'Sort tickets',
            agent_id: 'agent-1',
            config: { model_name: 'some-model', timeout: 90, retryAttempts: 2 },
        })
    })

    it('keeps the panel open on Apply', async () => {
        const editor = await openEditor()
        fireEvent.click(editor.nodeBox('n1'))
        fireEvent.change(await screen.findByLabelText('Label'), { target: { value: 'Sort tickets' } })
        fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
        await settle()
        expect(screen.getByLabelText('Label')).toHaveValue('Sort tickets')
    })

    it('keeps a step\'s description', async () => {
        const editor = await openEditor()
        fireEvent.click(editor.nodeBox('n1'))
        fireEvent.change(await screen.findByLabelText('Description (Optional)'), { target: { value: 'Sorts by topic' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save & Close' }))
        const { nodes } = await save()
        expect(nodes[0].config).toEqual({ ...chain.nodes[0].config, retryDelay: 1, description: 'Sorts by topic' })
    })

    it('deletes a selected connection for good', async () => {
        const editor = await openEditor()
        fireEvent.click(editor.edgePath('e2'))
        fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }))
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
        fireEvent.click(screen.getByRole('button', { name: /Delete Selected/ }))
        await settle()

        expect(editor.edges()).toHaveLength(1)
        expect((await save()).edges.map(e => e.edge_id)).toEqual(['e1'])
    })

    it('deletes a selected step from the toolbar', async () => {
        const editor = await openEditor()
        editor.selectStep('n2')
        fireEvent.click(screen.getByRole('button', { name: /Delete Selected/ }))
        await settle()

        const saved = await save()
        expect(saved.nodes.map(n => n.node_id)).toEqual(['n1', 'n3'])
        expect(saved.edges).toEqual([])
    })

    it('deletes a selected step and its connections with the Delete key', async () => {
        const editor = await openEditor()
        editor.selectStep('n2')
        fireEvent.keyDown(document.body, { key: 'Delete' })
        fireEvent.keyUp(document.body, { key: 'Delete' })
        await settle()

        expect(screen.queryByText('Refund')).not.toBeInTheDocument()
        const saved = await save()
        expect(saved.nodes.map(n => n.node_id)).toEqual(['n1', 'n3'])
        expect(saved.edges).toEqual([])
    })

    it('keeps a new connection when another step is added afterwards', async () => {
        const editor = await openEditor()
        editor.connect('n1', 'n3')
        await waitFor(() => expect(editor.edges()).toHaveLength(3))
        await settle()

        fireEvent.click(screen.getByRole('button', { name: 'Add Node' }))
        fireEvent.click(await screen.findByText('Editor'))
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
        await settle()

        const saved = await save()
        expect(saved.nodes).toHaveLength(4)
        expect(saved.nodes[3]).toMatchObject({ node_type: 'agent', agent_id: 'agent-2', label: 'Editor' })
        expect(saved.edges).toHaveLength(3)
        expect(saved.edges[2]).toMatchObject({ source_node_id: 'n1', target_node_id: 'n3', condition: {} })
    })

    it('keeps a new connection when another one gets a condition', async () => {
        const editor = await openEditor()
        editor.connect('n1', 'n3')
        await waitFor(() => expect(editor.edges()).toHaveLength(3))
        await settle()
        fireEvent.click(editor.edgePath('e2'))
        fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Save' }))
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
        expect((await save()).edges).toHaveLength(3)
    })
})
