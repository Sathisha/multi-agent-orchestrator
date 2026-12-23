// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { renderWithProviders } from '../test/render'
import type { ToolApproval } from '../api/toolApprovals'

const api = vi.hoisted(() => ({
    listToolApprovals: vi.fn(),
    approveToolCall: vi.fn(),
    rejectToolCall: vi.fn(),
}))
vi.mock('../api/toolApprovals', () => api)

import ApprovalsWorkspace from './ApprovalsWorkspace'
import { PENDING_APPROVALS_COUNT_KEY } from '../hooks/usePendingApprovals'

const approval = (overrides: Partial<ToolApproval> = {}) => ({
    id: 'ap-1',
    tool_name: 'send_email',
    arguments: { to: 'ops@example.com' },
    status: 'pending',
    agent_name: 'Support bot',
    requested_by_email: 'ada@example.com',
    created_at: '2026-12-20T10:00:00Z',
    expires_at: '2026-12-21T10:00:00Z',
    ...overrides,
}) as ToolApproval

beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
})

describe('ApprovalsWorkspace', () => {
    it('says so when nothing is waiting', async () => {
        api.listToolApprovals.mockResolvedValue({ items: [], total: 0 })
        renderWithProviders(<ApprovalsWorkspace />)

        expect(await screen.findByText('Nothing is waiting for approval.')).toBeInTheDocument()
        expect(api.listToolApprovals).toHaveBeenCalledWith('pending', 100)
    })

    it('lists pending calls with their agent and arguments', async () => {
        api.listToolApprovals.mockResolvedValue({ items: [approval()], total: 1 })
        renderWithProviders(<ApprovalsWorkspace />)

        const row = (await screen.findAllByTestId('approval-row'))[0]
        expect(within(row).getByText('send_email')).toBeInTheDocument()
        expect(within(row).getByText('Support bot')).toBeInTheDocument()
        expect(within(row).getByRole('button', { name: 'Approve' })).toBeInTheDocument()
        expect(screen.getByRole('tab', { name: 'Waiting (1)' })).toBeInTheDocument()
    })

    it('updates the navigation badge with the count it shows', async () => {
        api.listToolApprovals.mockResolvedValue({ items: [approval()], total: 4 })
        const { queryClient } = renderWithProviders(<ApprovalsWorkspace />)

        await screen.findByRole('tab', { name: 'Waiting (4)' })
        await waitFor(() => expect(queryClient.getQueryData(PENDING_APPROVALS_COUNT_KEY)).toBe(4))
    })

    it('approves a call with the typed reason and reports the result', async () => {
        api.listToolApprovals.mockResolvedValue({ items: [approval()], total: 1 })
        api.approveToolCall.mockResolvedValue(approval({ status: 'approved' }))
        renderWithProviders(<ApprovalsWorkspace />)

        fireEvent.click(await screen.findByRole('button', { name: 'Approve' }))
        const dialog = await screen.findByRole('dialog')
        fireEvent.change(within(dialog).getByLabelText('Reason (optional)'), { target: { value: ' looks fine ' } })
        fireEvent.click(within(dialog).getByRole('button', { name: 'Approve' }))

        await waitFor(() => expect(api.approveToolCall).toHaveBeenCalledWith('ap-1', 'looks fine'))
        expect(await screen.findByText(/send_email approved/)).toBeInTheDocument()
        expect(api.rejectToolCall).not.toHaveBeenCalled()
    })

    it('shows a workflow step with its workflow and instructions', async () => {
        const step = approval({
            kind: 'workflow_step', tool_name: 'Sign-off', instructions: 'Check the tone',
            agent_name: undefined, chain_name: 'Newsletter', chain_node_id: 'approval-1',
        })
        api.listToolApprovals.mockResolvedValue({ items: [step], total: 1 })
        renderWithProviders(<ApprovalsWorkspace />)

        const row = (await screen.findAllByTestId('approval-row'))[0]
        expect(within(row).getByText('Newsletter')).toBeInTheDocument()
        expect(within(row).getByText('Check the tone')).toBeInTheDocument()
        fireEvent.click(within(row).getByRole('button', { name: 'Reject' }))
        expect(await screen.findByText(/The workflow stops here/)).toBeInTheDocument()
    })

    const inputStep = () => approval({
        kind: 'workflow_input', tool_name: 'Brief', agent_name: undefined, chain_name: 'Newsletter',
        input_fields: [
            { name: 'message', label: 'Text', type: 'multiline', default: 'Draft', required: true },
            { name: 'copies', type: 'number', required: true },
            { name: 'urgent', type: 'boolean' },
        ],
    })

    const openForm = async () => {
        api.listToolApprovals.mockResolvedValue({ items: [inputStep()], total: 1 })
        renderWithProviders(<ApprovalsWorkspace />)
        fireEvent.click(await screen.findByRole('button', { name: 'Answer' }))
        return within(await screen.findByRole('dialog'))
    }

    it('collects the answers of an input step', async () => {
        api.approveToolCall.mockResolvedValue({ ...inputStep(), status: 'approved' })
        const dialog = await openForm()

        expect(dialog.getByLabelText(/Text/)).toHaveValue('Draft')
        expect(dialog.getByRole('button', { name: 'Submit' })).toBeDisabled()
        fireEvent.change(dialog.getByLabelText(/Text/), { target: { value: 'Final' } })
        fireEvent.change(dialog.getByLabelText(/copies/), { target: { value: '2.5' } })
        fireEvent.click(dialog.getByLabelText('urgent'))
        fireEvent.click(dialog.getByRole('button', { name: 'Submit' }))

        await waitFor(() => expect(api.approveToolCall).toHaveBeenCalledWith(
            'ap-1', undefined, { message: 'Final', copies: 2.5, urgent: true },
        ))
        expect(await screen.findByText('Brief answered.')).toBeInTheDocument()
    })

    it('keeps the form open when the server refuses the answers', async () => {
        api.approveToolCall.mockRejectedValue({ response: { status: 422, data: { detail: 'copies must be a number' } } })
        const dialog = await openForm()
        fireEvent.change(dialog.getByLabelText(/copies/), { target: { value: '2' } })
        fireEvent.click(dialog.getByRole('button', { name: 'Submit' }))

        expect(await dialog.findByText('copies must be a number')).toBeInTheDocument()
        expect(dialog.getByLabelText(/copies/)).toHaveValue(2)
    })

    it('shows the server error when a rejection fails', async () => {
        api.listToolApprovals.mockResolvedValue({ items: [approval()], total: 1 })
        api.rejectToolCall.mockRejectedValue({ response: { data: { detail: 'Approval has expired' } } })
        renderWithProviders(<ApprovalsWorkspace />)

        fireEvent.click(await screen.findByRole('button', { name: 'Reject' }))
        const dialog = await screen.findByRole('dialog')
        fireEvent.click(within(dialog).getByRole('button', { name: 'Reject' }))

        expect(await screen.findByText('Approval has expired')).toBeInTheDocument()
        expect(api.rejectToolCall).toHaveBeenCalledWith('ap-1', undefined)
    })

    it('loads every decision on the All tab', async () => {
        api.listToolApprovals.mockResolvedValue({ items: [], total: 0 })
        renderWithProviders(<ApprovalsWorkspace />)

        fireEvent.click(await screen.findByRole('tab', { name: 'All' }))

        expect(await screen.findByText('Nothing has needed approval yet.')).toBeInTheDocument()
        expect(api.listToolApprovals).toHaveBeenCalledWith(undefined, 100)
    })
})
