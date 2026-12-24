import type { Page } from '@playwright/test'
import { expect, expectRunStatus, runWorkflow, test } from './test'
import { createAgent, unique } from './api'

/** Adds a step in the workflow editor by its name in the Add Node dialog. */
async function addStep(page: Page, name: string) {
    await page.getByRole('button', { name: 'Add Node' }).click()
    await page.getByRole('dialog').getByRole('button', { name }).click()
    await expect(page.locator('.react-flow__node').filter({ hasText: name })).toBeVisible()
}

/** Drags a connection from the bottom of one step to the top of another. */
async function connect(page: Page, from: string, to: string) {
    const step = (name: string) => page.locator('.react-flow__node').filter({ hasText: name })
    await step(from).locator('.react-flow__handle-bottom').dragTo(step(to).locator('.react-flow__handle-top'))
}

test('builds a workflow in the editor and runs it', async ({ adminPage: page, api }) => {
    const writer = await createAgent(api, unique('Writer'))
    const editor = await createAgent(api, unique('Editor'))

    await page.goto('/chains')
    await page.getByRole('button', { name: 'Create Workflow' }).click()
    await page.getByLabel('Workflow Name').fill(unique('Write and edit'))
    await page.getByRole('button', { name: 'Create', exact: true }).click()
    await expect(page).toHaveURL(/\/chains\/[0-9a-f-]{36}$/)

    await addStep(page, writer.name)
    await addStep(page, editor.name)
    await page.getByRole('button', { name: 'fit view' }).click()
    await connect(page, writer.name, editor.name)
    await expect(page.locator('.react-flow__edge')).toHaveCount(1)

    const saved = page.waitForEvent('dialog')
    page.once('dialog', (dialog) => dialog.accept())
    await page.getByRole('button', { name: 'Save Chain' }).click()
    expect((await saved).message()).toBe('Chain saved successfully!')

    const run = await runWorkflow(page, 'a haiku')
    await expectRunStatus(run, 'completed')

    // The second agent got the first one's answer.
    await run.locator('.MuiAccordionSummary-root').filter({ hasText: editor.name }).click()
    await expect(run.getByText(/Stub reply to: .*Stub reply to: .*a haiku/s).first()).toBeVisible()
})
