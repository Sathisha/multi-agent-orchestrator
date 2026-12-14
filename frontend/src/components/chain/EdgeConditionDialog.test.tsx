// @vitest-environment jsdom
import React from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'

import EdgeConditionDialog from './EdgeConditionDialog'

afterEach(cleanup)

describe('EdgeConditionDialog', () => {
    it('saves an "equals" rule from an older chain as "eq", which the backend understands', () => {
        const onSave = vi.fn()
        render(
            <EdgeConditionDialog
                open
                onClose={() => {}}
                onSave={onSave}
                initialLabel="Refund"
                initialConditions={[{ field: 'data.category', operator: 'equals', value: 'refund' }]}
            />
        )
        fireEvent.click(screen.getByRole('button', { name: 'Save' }))
        expect(onSave).toHaveBeenCalledWith('Refund', [{ field: 'data.category', operator: 'eq', value: 'refund' }])
    })

    it('accepts a nested field path typed by hand', () => {
        const onSave = vi.fn()
        render(<EdgeConditionDialog open onClose={() => {}} onSave={onSave} />)
        fireEvent.change(screen.getByLabelText('Field'), { target: { value: 'data.category' } })
        fireEvent.click(screen.getByRole('button', { name: 'Save' }))
        expect(onSave.mock.calls[0][1][0].field).toBe('data.category')
    })
})
