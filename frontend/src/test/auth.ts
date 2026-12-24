import { allows, type UserAccess } from '../auth/permissions'

/**
 * A signed-in user for screens that check permissions. In a test file:
 *
 *   vi.mock('../context/AuthContext', async () => (await import('../test/auth')).authContextMock)
 *   beforeEach(() => signInWith(['agent.view']))
 */
let access: UserAccess = { isSystemAdmin: false, roles: [], permissions: [] }
let userId = 'user-1'

export const signInWith = (permissions: string[], id = 'user-1') => {
    access = { isSystemAdmin: false, roles: [], permissions }
    userId = id
}

export const signInAsAdmin = (id = 'user-1') => {
    access = { isSystemAdmin: true, roles: ['super_admin'], permissions: [] }
    userId = id
}

export const authContextMock = {
    useAuth: () => ({
        isAuthenticated: true,
        isLoading: false,
        access,
        user: { id: userId },
        hasPermission: (p: string) => allows(access, p),
        hasRole: (r: string) => access.roles.includes(r),
        isSuperAdmin: () => access.isSystemAdmin,
    }),
}
