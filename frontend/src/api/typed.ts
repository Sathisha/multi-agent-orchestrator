/**
 * Typed calls to the backend, checked against its OpenAPI spec.
 *
 * Types come from ./generated/schema.ts, which `npm run gen:api` writes from
 * docs/api/openapi.json (see `make api-client`). Requests still go through the
 * shared axios client, so auth headers and token refresh work as before.
 *
 *   const agent = await api.get('/api/v1/agents/{agent_id}', { path: { agent_id: id } })
 *   const created = await api.post('/api/v1/agents/', { body: { name: 'Helper' } })
 *
 * The path is the spec's path, so a renamed route, a missing parameter or a
 * wrong body field is a type error instead of a runtime 404/422.
 */
import type { AxiosRequestConfig } from 'axios'
import apiClient from './client'
import type { components, paths } from './generated/schema'

/** Backend schemas by name, e.g. `Schemas['AgentResponse']`. */
export type Schemas = components['schemas']

type HttpMethod = 'get' | 'post' | 'put' | 'patch' | 'delete'
type ApiPath = Extract<keyof paths, `/api/v1/${string}`>
type Operation<P extends ApiPath, M extends HttpMethod> = NonNullable<paths[P][M]>

/** API paths that support method M. */
export type PathsFor<M extends HttpMethod> = {
    [P in ApiPath]: [Operation<P, M>] extends [never] ? never : P
}[ApiPath]

type JsonContent<T> = T extends { content: { 'application/json': infer J } } ? J : unknown
type SuccessStatus = 200 | 201 | 202 | 204

/** Body of a successful (2xx) JSON response. `unknown` where the backend declares no schema. */
export type ResponseOf<P extends ApiPath, M extends HttpMethod> =
    Operation<P, M> extends { responses: infer R } ? JsonContent<R[Extract<keyof R, SuccessStatus>]> : never

type PathOption<O> = O extends { parameters: { path: infer X } } ? { path: X } : { path?: never }
type QueryOption<O> = O extends { parameters: { query: infer X } }
    ? { query: X }
    : O extends { parameters: { query?: infer X } }
        ? [NonNullable<X>] extends [never] ? { query?: never } : { query?: NonNullable<X> }
        : { query?: never }
type BodyOption<O> = O extends { requestBody: { content: { 'application/json': infer B } } }
    ? { body: B }
    : O extends { requestBody?: { content: { 'application/json': infer B } } }
        ? { body?: B }
        : { body?: never }

/** Body of a JSON request to path P with method M. */
export type RequestBodyOf<P extends ApiPath, M extends HttpMethod> =
    BodyOption<Operation<P, M>> extends { body?: infer B } ? NonNullable<B> : never

export type RequestOptions<P extends ApiPath, M extends HttpMethod> =
    PathOption<Operation<P, M>> & QueryOption<Operation<P, M>> & BodyOption<Operation<P, M>> & {
        /** Extra axios options (headers, signal, ...). */
        config?: AxiosRequestConfig
    }

// Options may be left out only when nothing in them is required.
// eslint-disable-next-line @typescript-eslint/no-empty-object-type -- `{} extends O` tests that O has no required keys
type Args<O> = {} extends O ? [options?: O] : [options: O]

const API_PREFIX = '/api/v1'

/** Turns '/api/v1/agents/{agent_id}' plus { agent_id } into '/agents/<id>' for the axios client. */
export function buildUrl(path: string, params?: Record<string, unknown>): string {
    const relative = path.startsWith(API_PREFIX) ? path.slice(API_PREFIX.length) : path
    return relative.replace(/\{(\w+)\}/g, (_, name: string) => {
        const value = params?.[name]
        if (value === undefined || value === null) {
            throw new Error(`Missing path parameter "${name}" for ${path}`)
        }
        return encodeURIComponent(String(value))
    })
}

type RequestArgs = {
    path?: Record<string, unknown>
    query?: object
    body?: unknown
    config?: AxiosRequestConfig
}

async function request(method: HttpMethod, path: string, options?: RequestArgs): Promise<any> {
    const response = await apiClient.request({
        ...options?.config,
        method,
        url: buildUrl(path, options?.path),
        params: options?.query,
        data: options?.body,
    })
    return response.data
}

type TypedCall<M extends HttpMethod> =
    <P extends PathsFor<M>>(path: P, ...args: Args<RequestOptions<P, M>>) => Promise<ResponseOf<P, M>>

function method<M extends HttpMethod>(m: M): TypedCall<M> {
    const call = (path: string, options?: RequestArgs) => request(m, path, options)
    return call as unknown as TypedCall<M>
}

export const api = {
    get: method('get'),
    post: method('post'),
    put: method('put'),
    patch: method('patch'),
    delete: method('delete'),
}
