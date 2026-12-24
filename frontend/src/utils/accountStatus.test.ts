import { describe, expect, it } from 'vitest'
import { accountStatus, statusFields } from './accountStatus'

describe('accountStatus', () => {
    it.each([
        ['active', true, 'active'],
        // Switched off, or back on, by a version that changed only one field
        ['active', false, 'inactive'],
        ['inactive', true, 'active'],
        ['inactive', false, 'inactive'],
        ['suspended', true, 'suspended'],
        ['suspended', false, 'suspended'],
        [null, true, 'active'],
    ])('reads %s with is_active %s as %s', (status, is_active, expected) => {
        expect(accountStatus({ status, is_active })).toBe(expected)
    })

    it('lets only active accounts sign in', () => {
        expect(statusFields('active')).toEqual({ status: 'active', is_active: true })
        expect(statusFields('suspended')).toEqual({ status: 'suspended', is_active: false })
    })
})
