import { api } from './typed'
import {
    ChatSession,
    ChatMessage,
    ChatSessionCreateRequest,
    ChatMessageCreateRequest
} from '../types/chat'

export const listSessions = (params?: {
    skip?: number
    limit?: number
}): Promise<ChatSession[]> =>
    api.get('/api/v1/chat/sessions', { query: params })

export const createSession = (request: ChatSessionCreateRequest): Promise<ChatSession> =>
    api.post('/api/v1/chat/sessions', { body: request })

export const getSession = (sessionId: string): Promise<ChatSession> =>
    api.get('/api/v1/chat/sessions/{session_id}', { path: { session_id: sessionId } })

export const sendMessage = (
    sessionId: string,
    request: ChatMessageCreateRequest
): Promise<ChatMessage> =>
    api.post('/api/v1/chat/sessions/{session_id}/messages', { path: { session_id: sessionId }, body: request })
