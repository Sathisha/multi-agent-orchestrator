import React from 'react'
import { useAuth } from '../context/AuthContext'

interface PermissionGuardProps {
    permission?: string
    role?: string
    requireSuperAdmin?: boolean
    fallback?: React.ReactNode
    children: React.ReactNode
}

/**
 * PermissionGuard - renders children only when the current user may use them.
 *
 * Usage:
 * <PermissionGuard permission={ACCESS.agents.create}>
 *   <Button>Create Agent</Button>
 * </PermissionGuard>
 *
 * <PermissionGuard requireSuperAdmin fallback={<AccessDenied />}>
 *   <AdminPanel />
 * </PermissionGuard>
 *
 * System admins pass every check. The backend enforces the same rules; this
 * only hides what the user would be refused.
 */
export const PermissionGuard: React.FC<PermissionGuardProps> = ({
    permission,
    role,
    requireSuperAdmin,
    fallback = null,
    children
}) => {
    const { hasPermission, hasRole, isSuperAdmin, isAuthenticated } = useAuth()

    if (!isAuthenticated) return <>{fallback}</>
    if (requireSuperAdmin && !isSuperAdmin()) return <>{fallback}</>
    if (permission && !hasPermission(permission)) return <>{fallback}</>
    if (role && !hasRole(role) && !isSuperAdmin()) return <>{fallback}</>

    return <>{children}</>
}

export default PermissionGuard
