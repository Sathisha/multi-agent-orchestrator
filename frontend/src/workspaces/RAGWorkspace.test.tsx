// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { renderWithProviders } from '../test/render'
import { signInWith } from '../test/auth'
import type { RAGSource } from '../api/rag'

const api = vi.hoisted(() => ({
    getRAGSources: vi.fn(),
    addWebsiteSource: vi.fn(),
    uploadPDFSource: vi.fn(),
    deleteRAGSource: vi.fn(),
    queryRAG: vi.fn(),
    updateSourceVisibility: vi.fn(),
    getSourceRoles: vi.fn(),
    assignRoleToSource: vi.fn(),
    removeRoleFromSource: vi.fn(),
}))
const getRoles = vi.hoisted(() => vi.fn())
vi.mock('../api/rag', () => api)
vi.mock('../api/roles', () => ({ getRoles }))
vi.mock('../context/AuthContext', async () => (await import('../test/auth')).authContextMock)

import RAGWorkspace from './RAGWorkspace'

const source = (overrides: Partial<RAGSource> = {}): RAGSource => ({
    id: 's1', name: 'Handbook', source_type: 'website', content_source: 'https://example.com/', status: 'completed',
    owner_id: 'me', is_public: false, processing_metadata: {}, created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z', ...overrides,
})
const refused = (detail: string) => ({ response: { status: 400, data: { detail } } })
const change = (element: HTMLElement, value: string) => fireEvent.change(element, { target: { value } })

beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getRAGSources.mockResolvedValue([source()])
    api.getSourceRoles.mockResolvedValue([])
    getRoles.mockReset().mockResolvedValue([{ id: 'r1', name: 'reader' }])
    signInWith(['agent.view', 'agent.manage', 'agent.execute'], 'me')
})

describe('RAGWorkspace sources', () => {
    it('tells an empty list from one that could not be loaded', async () => {
        api.getRAGSources.mockResolvedValue([])
        const { unmount } = renderWithProviders(<RAGWorkspace />)
        expect(await screen.findByText('No sources added yet.')).toBeInTheDocument()
        unmount()

        api.getRAGSources.mockRejectedValue(refused('Vector store is down'))
        renderWithProviders(<RAGWorkspace />)
        expect(await screen.findByText('Vector store is down')).toBeInTheDocument()
        expect(screen.queryByText('No sources added yet.')).not.toBeInTheDocument()
    })

    it('says why a source failed', async () => {
        api.getRAGSources.mockResolvedValue([source({ status: 'failed', processing_metadata: { error: 'No content extracted' } })])
        renderWithProviders(<RAGWorkspace />)
        expect(await screen.findByText('No content extracted')).toBeInTheDocument()
    })

    it('lets only the owner change a source', async () => {
        api.getRAGSources.mockResolvedValue([source({ owner_id: 'someone-else', is_public: true })])
        renderWithProviders(<RAGWorkspace />)
        expect(await screen.findByText('Handbook')).toBeInTheDocument()
        expect(screen.queryByLabelText('Manage access')).not.toBeInTheDocument()
        expect(screen.queryByLabelText('Delete source')).not.toBeInTheDocument()
    })

    it('shows why a source could not be deleted', async () => {
        const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
        api.deleteRAGSource.mockRejectedValue(refused('Source not found'))
        renderWithProviders(<RAGWorkspace />)
        fireEvent.click(await screen.findByLabelText('Delete source'))
        expect(await screen.findByText('Source not found')).toBeInTheDocument()
        confirm.mockRestore()
    })
})

describe('RAGWorkspace adding', () => {
    const openAdd = async () => {
        renderWithProviders(<RAGWorkspace />)
        fireEvent.click(await screen.findByRole('button', { name: 'Add Source' }))
        return within(screen.getByRole('dialog'))
    }

    it.each([[true], [false]])('adds a website, public: %s', async (isPublic) => {
        api.addWebsiteSource.mockResolvedValue(source())
        const dialog = await openAdd()
        if (isPublic) fireEvent.click(dialog.getByRole('checkbox'))
        change(dialog.getByLabelText('Name'), 'Docs')
        change(dialog.getByLabelText('URL'), 'https://example.com')
        fireEvent.click(dialog.getByRole('button', { name: 'Add Website' }))

        await waitFor(() => expect(api.addWebsiteSource).toHaveBeenCalled())
        expect(api.addWebsiteSource.mock.calls[0][0]).toEqual({ name: 'Docs', url: 'https://example.com', is_public: isPublic })
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    })

    it('uploads a PDF with its visibility', async () => {
        api.uploadPDFSource.mockResolvedValue(source())
        const dialog = await openAdd()
        fireEvent.click(dialog.getByRole('checkbox'))
        fireEvent.click(dialog.getByRole('tab', { name: 'PDF Document' }))
        const file = new File(['%PDF'], 'guide.pdf', { type: 'application/pdf' })
        fireEvent.change(dialog.getByLabelText('PDF file'), { target: { files: [file] } })
        fireEvent.click(dialog.getByRole('button', { name: 'Upload & Process' }))

        await waitFor(() => expect(api.uploadPDFSource).toHaveBeenCalledWith(file, 'guide.pdf', true))
    })

    it('keeps the form open with the reason when a URL is refused', async () => {
        api.addWebsiteSource.mockRejectedValue(refused('Private addresses are not allowed'))
        const dialog = await openAdd()
        change(dialog.getByLabelText('Name'), 'Router')
        change(dialog.getByLabelText('URL'), 'http://192.168.0.1')
        fireEvent.click(dialog.getByRole('button', { name: 'Add Website' }))

        expect(await dialog.findByText('Private addresses are not allowed')).toBeInTheDocument()
        expect(dialog.getByLabelText('URL')).toHaveValue('http://192.168.0.1')
    })
})

describe('RAGWorkspace access', () => {
    const openAccess = async () => {
        renderWithProviders(<RAGWorkspace />)
        fireEvent.click(await screen.findByLabelText('Manage access'))
        return within(screen.getByRole('dialog'))
    }

    it('shows the visibility the server reports', async () => {
        api.updateSourceVisibility.mockResolvedValue(source({ is_public: true }))
        const dialog = await openAccess()
        fireEvent.click(dialog.getByLabelText('Public Access'))
        await waitFor(() => expect(dialog.getByLabelText('Public Access')).toBeChecked())
        expect(api.updateSourceVisibility).toHaveBeenCalledWith('s1', true)
    })

    it('gives a role access', async () => {
        api.assignRoleToSource.mockResolvedValue(undefined)
        const dialog = await openAccess()
        expect(await dialog.findByText('No specific roles assigned')).toBeInTheDocument()
        fireEvent.mouseDown(dialog.getByRole('combobox', { name: 'Select Role' }))
        fireEvent.click(await screen.findByRole('option', { name: 'reader' }))
        api.getSourceRoles.mockResolvedValue([{ role_id: 'r1', role_name: 'reader', access_type: 'view' }])
        fireEvent.click(dialog.getByRole('button', { name: 'Add' }))

        expect(await dialog.findByLabelText('Remove reader')).toBeInTheDocument()
        expect(api.assignRoleToSource).toHaveBeenCalledWith('s1', 'r1', 'view')
    })

    it('shows a refused change and leaves the switch as it was', async () => {
        api.updateSourceVisibility.mockRejectedValue(refused('Only owner can change visibility'))
        const dialog = await openAccess()
        fireEvent.click(dialog.getByLabelText('Public Access'))
        expect(await dialog.findByText('Only owner can change visibility')).toBeInTheDocument()
        expect(dialog.getByLabelText('Public Access')).not.toBeChecked()
    })
})

describe('RAGWorkspace test retrieval', () => {
    const search = async (query: string) => {
        renderWithProviders(<RAGWorkspace />)
        const box = await screen.findByPlaceholderText('Ask a question...')
        change(box, query)
        fireEvent.keyPress(box, { key: 'Enter', charCode: 13 })
    }

    it('lists the matching passages', async () => {
        api.queryRAG.mockResolvedValue([{ content: 'Ten days', score: 0.8123, metadata: { source_name: 'Handbook' } }])
        await search('holiday')
        expect(await screen.findByText('Ten days')).toBeInTheDocument()
        expect(screen.getByText('Score: 0.812')).toBeInTheDocument()
        expect(api.queryRAG).toHaveBeenCalledWith('holiday')
    })

    it('says when nothing matches', async () => {
        api.queryRAG.mockResolvedValue([])
        await search('holiday')
        expect(await screen.findByText('Nothing found in your sources.')).toBeInTheDocument()
    })

    it('shows a failed search', async () => {
        api.queryRAG.mockRejectedValue(refused('Embedding model missing'))
        await search('holiday')
        expect(await screen.findByText('Embedding model missing')).toBeInTheDocument()
    })

    it('does not search for users who may not run agents', async () => {
        signInWith(['agent.view'], 'me')
        await search('holiday')
        expect(screen.queryByLabelText('Search')).not.toBeInTheDocument()
        expect(api.queryRAG).not.toHaveBeenCalled()
    })
})
