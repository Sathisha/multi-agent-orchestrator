import { expect, signIn, test } from './test'
import { ADMIN_EMAIL } from './settings'

test('sends anonymous visitors to the login page', async ({ page }) => {
    await page.goto('/chains')
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByRole('button', { name: 'Login' })).toBeVisible()
})

test('refuses a wrong password', async ({ page }) => {
    await signIn(page, ADMIN_EMAIL, 'not-the-password')
    await expect(page.getByRole('alert')).toBeVisible()
    await expect(page).toHaveURL(/\/login$/)
})

test('signs in, stays signed in after a reload, and signs out', async ({ page }) => {
    await signIn(page)
    await expect(page.getByText(/^Your Agents/)).toBeVisible()

    await page.reload()
    await expect(page.getByText(/^Your Agents/)).toBeVisible()

    await page.locator('[aria-haspopup="true"]').filter({ has: page.locator('.MuiAvatar-root') }).click()
    await page.getByRole('menuitem', { name: 'Logout' }).click()
    await expect(page).toHaveURL(/\/login$/)

    await page.goto('/agents')
    await expect(page).toHaveURL(/\/login$/)
})
