import React from 'react'
import { Outlet } from 'react-router-dom'
import PermissionGuard from '../components/PermissionGuard'
import AccessDenied from '../components/auth/AccessDenied'

interface RequirePermissionProps {
    permission?: string
    requireSuperAdmin?: boolean
}

/** Route element: renders the nested routes, or AccessDenied without the permission. */
const RequirePermission: React.FC<RequirePermissionProps> = ({ permission, requireSuperAdmin }) => (
    <PermissionGuard permission={permission} requireSuperAdmin={requireSuperAdmin} fallback={<AccessDenied />}>
        <Outlet />
    </PermissionGuard>
)

export default RequirePermission
