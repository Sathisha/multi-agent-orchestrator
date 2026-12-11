// @vitest-environment jsdom
import React, { useState } from 'react'
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import ToolAccessSettings, { AccessDraft, accessRequest, draftFromTool } from './ToolAccessSettings'

const tool = { network_access: true, allowed_hosts: ['api.example.com'], secret_names: ['API_KEY'] }

const Harness = ({ onDraft }: { onDraft: (d: AccessDraft) => void }) => {
    const [draft, setDraft] = useState(draftFromTool(tool))
    return (
        <ToolAccessSettings
            tool={tool}
            editing
            draft={draft}
            onChange={(d) => {
                setDraft(d)
                onDraft(d)
            }}
        />
    )
}

afterEach(cleanup)

describe('ToolAccessSettings', () => {
    it('shows hosts and secret names, never values, when read-only', () => {
        render(<ToolAccessSettings tool={tool} editing={false} draft={draftFromTool(tool)} onChange={() => {}} />)
        expect(screen.getByText('api.example.com')).toBeTruthy()
        expect(screen.getByText('API_KEY')).toBeTruthy()
        expect(screen.getByText('On')).toBeTruthy()
    })

    it('adds and removes secrets as changes for the update request', () => {
        let last = draftFromTool(tool)
        render(<Harness onDraft={(d) => (last = d)} />)
        fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'NEW_KEY' } })
        fireEvent.change(screen.getByLabelText('Value'), { target: { value: 's3cret' } })
        fireEvent.click(screen.getByText('Add'))
        expect(screen.getByText('NEW_KEY (unsaved)')).toBeTruthy()
        expect(screen.queryByText(/s3cret/)).toBeNull()

        // Remove the stored one: sent as null.
        const chip = screen.getByText('API_KEY').closest('.MuiChip-root') as HTMLElement
        fireEvent.click(chip.querySelector('.MuiChip-deleteIcon') as Element)
        expect(accessRequest(last).fields).toEqual({
            requires_approval: false,
            network_access: true,
            allowed_hosts: ['api.example.com'],
            secrets: { NEW_KEY: 's3cret', API_KEY: null },
        })
    })

    it('blocks saving with network on and no hosts', () => {
        const draft = { ...draftFromTool(tool), hostsText: '' }
        expect(accessRequest(draft).problems).toHaveLength(1)
        expect(accessRequest(draftFromTool({})).fields).toEqual({ requires_approval: false, network_access: false, allowed_hosts: [] })
    })
})

describe('ToolAccessSettings approval switch', () => {
    it('sends requires_approval with the update', () => {
        let last = draftFromTool(tool)
        render(<Harness onDraft={(d) => (last = d)} />)
        fireEvent.click(screen.getByLabelText('Needs approval'))
        expect(accessRequest(last).fields.requires_approval).toBe(true)
    })

    it('says whether calls wait for approval when read-only', () => {
        const gated = { ...tool, requires_approval: true }
        render(<ToolAccessSettings tool={gated} editing={false} draft={draftFromTool(gated)} onChange={() => {}} />)
        expect(screen.getByText(/each call an agent makes waits for approval/)).toBeTruthy()
    })
})
