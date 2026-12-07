import { api, type Schemas } from './typed'

/** A role with its permissions, readable by any logged-in user. */
export type Role = Schemas['RoleDetailResponse']

export const getRoles = (): Promise<Role[]> =>
    api.get('/api/v1/auth/roles/')
