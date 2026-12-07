import { api, type Schemas } from './typed'

// Types come from the backend's OpenAPI spec (see ./typed.ts).
export type APIKey = Schemas['APIKeyResponse']
export type CreateAPIKeyRequest = Schemas['APIKeyRequest']
/** `key` is the plain-text key, returned only once. */
export type CreateAPIKeyResponse = Schemas['APIKeyCreateResponse']
export type APIKeyListResponse = Schemas['APIKeyListResponse']

export const getAPIKeys = (skip = 0, limit = 100): Promise<APIKeyListResponse> =>
    api.get('/api/v1/api-keys/', { query: { skip, limit } })

export const createAPIKey = (data: CreateAPIKeyRequest): Promise<CreateAPIKeyResponse> =>
    api.post('/api/v1/api-keys/', { body: data })

export const revokeAPIKey = async (apiKeyId: string): Promise<void> => {
    await api.delete('/api/v1/api-keys/{api_key_id}', { path: { api_key_id: apiKeyId } })
}
