import { expect, test as base, type APIRequestContext, type Locator, type Page } from '@playwright/test'
import { adminApi } from './api'
import { ADMIN_EMAIL, ADMIN_PASSWORD } from './settings'

export { expect }

export async function signIn(page: Page, email = ADMIN_EMAIL, password = ADMIN_PASSWORD) {
    await page.goto('/login')
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password').fill(password)
    await page.getByRole('button', { name: 'Login' }).click()
}

/** `api`: the backend as the admin. `adminPage`: a page signed in as the admin. */
export const test = base.extend<{ api: APIRequestContext, adminPage: Page }>({
    // eslint-disable-next-line no-empty-pattern
    api: async ({}, provide) => {
        const api = await adminApi()
        await provide(api)
        await api.dispose()
    },
    adminPage: async ({ page }, provide) => {
        await signIn(page)
        await expect(page).toHaveURL(/\/agents$/)
        await provide(page)
    },
})

/** Starts the open workflow from its Test Workflow dialog and returns that dialog. */
export async function runWorkflow(page: Page, input: string) {
    await page.getByRole('button', { name: 'Test Workflow' }).click()
    const run = page.getByRole('dialog')
    await run.getByPlaceholder('Enter plain text or JSON...').fill(input)
    await run.getByRole('button', { name: 'Start Execution' }).click()
    return run
}

/** The run's status chip in that dialog's header. The page asks for the status every 10 seconds. */
export async function expectRunStatus(run: Locator, status: string) {
    await expect(run.locator('.MuiChip-root').filter({ hasText: new RegExp(`^${status}$`) }).first()).toBeVisible({ timeout: 30_000 })
}
