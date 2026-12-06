import { useAuth } from '../context/AuthContext'

/**
 * Permission checks for the current user.
 *
 * const { hasPermission, isAdmin } = usePermissions()
 * if (hasPermission(ACCESS.agents.create)) { ... }
 *
 * System admins pass every check.
 */
export const usePermissions = () => {
    const { hasPermission, isSuperAdmin, isLoading, user, access } = useAuth()

    return {
        hasPermission,
        hasAnyPermission: (...permissions: string[]) => permissions.some(hasPermission),
        hasAllPermissions: (...permissions: string[]) => permissions.every(hasPermission),
        isAdmin: isSuperAdmin(),
        isLoading,
        currentUser: user,
        access,
    }
}
