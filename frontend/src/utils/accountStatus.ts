import type { User } from '../api/users'

export const ACCOUNT_STATUSES = ['active', 'inactive', 'suspended'] as const
export type AccountStatus = typeof ACCOUNT_STATUSES[number]

/**
 * One status from the two fields the server stores. `is_active` decides whether
 * the user can sign in; older accounts can have a `status` that disagrees with it.
 */
export const accountStatus = (user: Pick<User, 'status' | 'is_active'>): AccountStatus => {
    if (user.status === 'suspended') return 'suspended'
    return user.is_active ? 'active' : 'inactive'
}

/** Both fields, in agreement, for a create or update request. */
export const statusFields = (status: AccountStatus) => ({ status, is_active: status === 'active' })
