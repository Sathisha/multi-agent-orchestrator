import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig, devices } from '@playwright/test'
import { ADMIN_EMAIL, ADMIN_PASSWORD, BACKEND_URL, FRONTEND_URL, OLLAMA_URL } from './settings'

// Browser tests against the real backend and the built frontend. Playwright starts both, plus a
// stand-in for Ollama. The only thing to provide is an empty Postgres database: see frontend/README.md.
const databaseUrl = process.env.E2E_DATABASE_URL
if (!databaseUrl) {
    // No default on purpose: the run migrates and seeds this database and leaves its records there.
    throw new Error('Set E2E_DATABASE_URL to a throwaway database, e.g. postgresql://postgres@localhost:5432/e2e')
}
const env = { ...process.env } as Record<string, string>
const portOf = (url: string) => new URL(url).port

export default defineConfig({
    testDir: '.',
    // Not *.spec.ts or *.test.ts: Vitest would pick those up.
    testMatch: '*.e2e.ts',
    outputDir: '../test-results',
    globalSetup: './global-setup.ts',
    forbidOnly: !!process.env.CI,
    // A retry in CI records a trace. The test is still reported as flaky.
    retries: process.env.CI ? 1 : 0,
    workers: 2,
    timeout: 60_000,
    expect: { timeout: 15_000 },
    reporter: process.env.CI ? [['github'], ['list'], ['html', { outputFolder: '../playwright-report', open: 'never' }]] : 'list',
    use: {
        baseURL: FRONTEND_URL,
        actionTimeout: 15_000,
        screenshot: 'only-on-failure',
        trace: 'on-first-retry',
    },
    projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } }],
    webServer: [
        {
            name: 'ollama',
            command: 'node stub-ollama.mjs',
            url: `${OLLAMA_URL}/api/tags`,
            env: { ...env, STUB_OLLAMA_PORT: portOf(OLLAMA_URL) },
        },
        {
            name: 'backend',
            command: [
                'uv run --frozen alembic upgrade head',
                'uv run --frozen python seed_data.py',
                `uv run --frozen uvicorn main:app --host 127.0.0.1 --port ${portOf(BACKEND_URL)}`,
            ].join(' && '),
            cwd: '../../backend',
            url: `${BACKEND_URL}/health`,
            timeout: 180_000,
            stdout: process.env.CI ? 'pipe' : 'ignore',
            env: {
                ...env,
                ENVIRONMENT: 'development',
                DATABASE_URL: databaseUrl,
                DATABASE_ASYNC_URL: databaseUrl.replace(/^postgres(ql)?:/, 'postgresql+asyncpg:'),
                SECURITY_SECRET_KEY: 'browser-tests-only-secret-key-0123456789',
                SEED_ADMIN_EMAIL: ADMIN_EMAIL,
                SEED_ADMIN_PASSWORD: ADMIN_PASSWORD,
                OLLAMA_BASE_URL: OLLAMA_URL,
                // No classifier model here; the rule checks still run.
                GUARDRAILS_CLASSIFIER: 'none',
                GUARDRAILS_ALLOW_RULES_ONLY: 'true',
                MEMORY_VECTOR_DB_PATH: mkdtempSync(join(tmpdir(), 'e2e-chroma-')),
            },
        },
        {
            name: 'frontend',
            command: `npx vite build && npx vite preview --host 127.0.0.1 --strictPort --port ${portOf(FRONTEND_URL)}`,
            cwd: '..',
            url: FRONTEND_URL,
            timeout: 180_000,
            env: { ...env, BACKEND_URL },
        },
    ],
})
