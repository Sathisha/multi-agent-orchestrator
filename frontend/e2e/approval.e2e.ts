import type { Page } from '@playwright/test'
import { expect, expectRunStatus, runWorkflow, test } from './test'
import { createApprovalWorkflow } from './api'

/** Runs the workflow up to its approval step, then opens that step on the Approvals page. */
async function runUntilApproval(page: Page, chainId: string, step: string) {
    await page.goto(`/chains/${chainId}`)
    const run = await runWorkflow(page, 'a press release')
    await expectRunStatus(run, 'awaiting_approval')
    await expect(run.getByText('This run waits for approval')).toBeVisible()

    await run.getByRole('link', { name: 'Open approvals' }).click()
    await expect(page).toHaveURL(/\/approvals$/)
    const row = page.getByTestId('approval-row').filter({ hasText: step })
    await expect(row).toContainText('Check the draft')
    return row
}

/** Opens the only run of the workflow from its history. The canvas then follows the run's status. */
async function openRun(page: Page, chainId: string) {
    await page.goto(`/chains/${chainId}`)
    await page.getByRole('button', { name: 'History' }).click()
    await page.locator('.MuiListItem-root').filter({ has: page.locator('.MuiChip-root') }).click()
}

const canvasStep = (page: Page, label: string) => page.locator('.react-flow__node').filter({ hasText: label })

test('a workflow waits for approval and continues once approved', async ({ adminPage: page, api }) => {
    const { chainId, step } = await createApprovalWorkflow(api)
    const row = await runUntilApproval(page, chainId, step)

    await row.getByRole('button', { name: 'Approve' }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Approve' }).click()
    await expect(page.getByText(`${step} approved.`)).toBeVisible()
    await expect(row).toBeHidden()

    await openRun(page, chainId)
    await expect(canvasStep(page, 'Publish')).toContainText('completed')
})

test('a rejected step stops the workflow', async ({ adminPage: page, api }) => {
    const { chainId, step } = await createApprovalWorkflow(api)
    const row = await runUntilApproval(page, chainId, step)

    await row.getByRole('button', { name: 'Reject' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Reason (optional)').fill('Not ready')
    await dialog.getByRole('button', { name: 'Reject' }).click()
    await expect(page.getByText(`${step} rejected.`)).toBeVisible()

    await openRun(page, chainId)
    await expect(canvasStep(page, step)).toContainText('rejected')
    await expect(canvasStep(page, 'Publish')).not.toContainText('completed')
})
