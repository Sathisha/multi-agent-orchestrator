import { api, type Schemas } from './typed'

// User and role administration (system admins). Types come from the backend's
// OpenAPI spec (see ./typed.ts).
export type User = Schemas['UserResponse']
export type UserDetail = Schemas['UserDetailResponse']
export type Role = Schemas['RoleResponse']
export type Permission = Schemas['PermissionResponse']
export type CreateUserRequest = Schemas['UserCreate']
export type UpdateUserRequest = Schemas['UserUpdateAdmin']
export type CreateRoleRequest = Schemas['RoleCreate']
export type UpdateRoleRequest = Schemas['RoleUpdate']

export const getUsers = (): Promise<User[]> =>
    api.get('/api/v1/auth/users')

export const getUser = (userId: string): Promise<User> =>
    api.get('/api/v1/auth/users/{user_id}', { path: { user_id: userId } })

export const createUser = (userData: CreateUserRequest): Promise<UserDetail> =>
    api.post('/api/v1/auth/users', { body: userData })

export const updateUser = (userId: string, userData: UpdateUserRequest): Promise<UserDetail> =>
    api.put('/api/v1/auth/users/{user_id}', { path: { user_id: userId }, body: userData })

export const deleteUser = async (userId: string): Promise<void> => {
    await api.delete('/api/v1/auth/users/{user_id}', { path: { user_id: userId } })
}

export const getRoles = (): Promise<Role[]> =>
    api.get('/api/v1/auth/roles')

export const getUserRoles = (userId: string): Promise<Role[]> =>
    api.get('/api/v1/auth/users/{user_id}/roles', { path: { user_id: userId } })

export const assignRole = async (userId: string, roleId: string): Promise<void> => {
    await api.post('/api/v1/auth/users/{user_id}/roles/{role_id}', { path: { user_id: userId, role_id: roleId } })
}

export const removeRole = async (userId: string, roleId: string): Promise<void> => {
    await api.delete('/api/v1/auth/users/{user_id}/roles/{role_id}', { path: { user_id: userId, role_id: roleId } })
}

export const createRole = (roleData: CreateRoleRequest): Promise<Role> =>
    api.post('/api/v1/auth/roles', { body: roleData })

export const updateRole = (roleId: string, roleData: UpdateRoleRequest): Promise<Role> =>
    api.put('/api/v1/auth/roles/{role_id}', { path: { role_id: roleId }, body: roleData })

export const deleteRole = async (roleId: string): Promise<void> => {
    await api.delete('/api/v1/auth/roles/{role_id}', { path: { role_id: roleId } })
}

export const getPermissions = (): Promise<Permission[]> =>
    api.get('/api/v1/auth/permissions')
