// @vitest-environment jsdom
import React from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import type { Node } from 'reactflow'
import { renderWithProviders } from '../../test/render'
import NodeConfigPanel from './NodeConfigPanel'

const step = (config = {}): Node => ({
    id: 'approval-1', position: { x: 0, y: 0 }, data: { label: 'Sign-off', nodeType: 'approval', config },
})

describe('NodeConfigPanel for an approval step', () => {
    it('saves the reviewer settings and no agent settings', () => {
        const onSave = vi.fn()
        renderWithProviders(<NodeConfigPanel node={step({ on_reject: 'continue' })} agents={[]} onClose={vi.fn()} onSave={onSave} />)

        fireEvent.change(screen.getByLabelText('Instructions for the reviewer'), { target: { value: ' Check the tone ' } })
        fireEvent.change(screen.getByLabelText('Expires after (hours)'), { target: { value: '0' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save & Close' }))

        expect(onSave).toHaveBeenCalledTimes(1)
        const [id, { data }] = onSave.mock.calls[0]
        expect(id).toBe('approval-1')
        expect(data.config).toEqual({ instructions: 'Check the tone', on_reject: 'continue', timeout_hours: 0 })
        expect(data).not.toHaveProperty('agentId')
    })

    it('leaves the expiry to the server when empty', () => {
        const onSave = vi.fn()
        renderWithProviders(<NodeConfigPanel node={step({ timeout_hours: 4 })} agents={[]} onClose={vi.fn()} onSave={onSave} />)

        fireEvent.change(screen.getByLabelText('Expires after (hours)'), { target: { value: '' } })
        fireEvent.click(screen.getByRole('button', { name: 'Apply' }))

        expect(onSave.mock.calls[0][1].data.config.timeout_hours).toBeUndefined()
    })
})

describe('NodeConfigPanel for an input step', () => {
    const inputStep = (fields: unknown[]): Node => ({
        id: 'input-1', position: { x: 0, y: 0 }, data: { label: 'Brief', nodeType: 'input', config: { fields } },
    })

    it('edits the fields and saves them', () => {
        const onSave = vi.fn()
        renderWithProviders(
            <NodeConfigPanel
                node={inputStep([{ name: 'tone', type: 'select', options: ['warm'], required: true }])}
                agents={[]} onClose={vi.fn()} onSave={onSave}
            />,
        )

        fireEvent.change(screen.getByLabelText('Choices, one per line'), { target: { value: 'warm\nformal \n\n' } })
        fireEvent.click(screen.getByRole('button', { name: 'Add field' }))
        fireEvent.change(screen.getAllByLabelText('Name')[1], { target: { value: 'notes' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save & Close' }))

        expect(onSave.mock.calls[0][1].data.config.fields).toEqual([
            { name: 'tone', type: 'select', options: ['warm', 'formal'], required: true },
            { name: 'notes', type: 'text', required: true },
        ])
    })

    it('points out names that cannot be used', () => {
        renderWithProviders(
            <NodeConfigPanel node={inputStep([{ name: 'a' }, { name: 'a' }])} agents={[]} onClose={vi.fn()} onSave={vi.fn()} />,
        )
        expect(screen.getAllByText('Used twice')).toHaveLength(2)
        fireEvent.change(screen.getAllByLabelText('Name')[0], { target: { value: 'approval' } })
        expect(screen.getByText('This name is reserved')).toBeInTheDocument()
    })
})

describe('NodeConfigPanel for an agent step', () => {
    const agents = [{ id: 'agent-1', name: 'Writer' }, { id: 'agent-2', name: 'Editor' }] as any
    const agentStep: Node = {
        id: 'n1', position: { x: 0, y: 0 },
        data: { label: 'Draft', nodeType: 'agent', agentId: 'agent-1', agentName: 'Writer', config: { model_name: 'some-model', description: 'First version' } },
    }

    it('switches the agent and keeps settings the panel does not show', () => {
        const onSave = vi.fn()
        renderWithProviders(<NodeConfigPanel node={agentStep} agents={agents} onClose={vi.fn()} onSave={onSave} />)

        expect(screen.getByLabelText('Description (Optional)')).toHaveValue('First version')
        fireEvent.mouseDown(screen.getByRole('combobox'))
        fireEvent.click(screen.getByRole('option', { name: 'Editor' }))
        fireEvent.click(screen.getByRole('button', { name: 'Save & Close' }))

        expect(onSave.mock.calls[0][1].data).toMatchObject({
            agentId: 'agent-2',
            agentName: 'Editor',
            config: { model_name: 'some-model', description: 'First version' },
        })
    })

    it('needs an agent before it can be saved', () => {
        const node = { ...agentStep, data: { ...agentStep.data, agentId: undefined } }
        renderWithProviders(<NodeConfigPanel node={node} agents={agents} onClose={vi.fn()} onSave={vi.fn()} />)
        expect(screen.getByRole('button', { name: 'Apply' })).toBeDisabled()
        expect(screen.getByRole('button', { name: 'Save & Close' })).toBeDisabled()
    })
})
