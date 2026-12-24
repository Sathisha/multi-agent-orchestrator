/** Shared by the Playwright config (which starts the servers) and the tests. */
const port = (name: string, fallback: number) => Number(process.env[name] || fallback)

export const BACKEND_URL = `http://127.0.0.1:${port('E2E_BACKEND_PORT', 8010)}`
export const FRONTEND_URL = `http://127.0.0.1:${port('E2E_FRONTEND_PORT', 4173)}`
export const OLLAMA_URL = `http://127.0.0.1:${port('E2E_OLLAMA_PORT', 11435)}`

export const ADMIN_EMAIL = 'admin@example.com'
/** Only for the throwaway test database; overrides nothing in a real install. */
export const ADMIN_PASSWORD = 'e2e-Admin-password-1'

export const MODEL_NAME = 'stub-model'
