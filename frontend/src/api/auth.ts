import { api, type Schemas } from './typed'

// Types come from the backend's OpenAPI spec (see ./typed.ts).
export type User = Schemas['UserResponse']
export type LoginRequest = Schemas['UserLogin']
export type RegisterRequest = Schemas['UserRegister']
export type AuthResponse = Schemas['TokenResponse']
export type MyPermissions = Schemas['MyPermissionsResponse']

export const login = (data: LoginRequest): Promise<AuthResponse> =>
    api.post('/api/v1/auth/login', { body: data })

export const register = (data: RegisterRequest): Promise<User> =>
    api.post('/api/v1/auth/register', { body: data })

export const getCurrentUser = (): Promise<User> =>
    api.get('/api/v1/auth/me')

/** The current user's roles and effective permissions, read from the database. */
export const getMyPermissions = (): Promise<MyPermissions> =>
    api.get('/api/v1/auth/me/permissions')

export const logout = async (): Promise<void> => {
    await api.post('/api/v1/auth/logout')
}

export const refreshAccessToken = (refreshToken: string): Promise<AuthResponse> =>
    api.post('/api/v1/auth/refresh', { body: { refresh_token: refreshToken } })
