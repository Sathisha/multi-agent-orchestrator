import { expect, test } from './test'
import { unique } from './api'
import { MODEL_NAME } from './settings'

test('creates an agent in the wizard and chats with it', async ({ adminPage: page }) => {
    const name = unique('Greeter')

    await page.getByRole('button', { name: 'Create Agent' }).first().click()
    const wizard = page.getByRole('dialog')
    await wizard.getByLabel('Agent Name').fill(name)
    await wizard.getByRole('button', { name: 'Next' }).click()
    await wizard.getByRole('combobox').click()
    await page.getByRole('option', { name: `${MODEL_NAME} (ollama)` }).click()
    await wizard.getByLabel('System Prompt').fill('You greet people.')
    await wizard.getByRole('button', { name: 'Next' }).click()
    await wizard.getByRole('button', { name: 'Next' }).click()
    await wizard.getByRole('button', { name: 'Create Agent' }).click()
    await expect(wizard).toBeHidden()

    await page.getByPlaceholder('Search agents...').fill(name)
    await page.locator('.MuiCard-root').getByText(name, { exact: true }).click()
    await page.getByRole('tab', { name: 'Chat & Test' }).click()
    const input = page.getByPlaceholder('Send a message to test your agent...')
    await input.fill('Hello there')
    await input.press('Enter')
    await expect(page.getByText('Stub reply to: Hello there')).toBeVisible()
})
