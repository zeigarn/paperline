import { expect } from '@playwright/test'
import type { Browser, Page } from '@playwright/test'

export type Role = 'admin' | 'operator' | 'approver'
export const ROLES: Role[] = ['admin', 'operator', 'approver']
export const PASSWORD = process.env.PAPERLINE_DEMO_PASSWORD ?? 'paperline-demo-2026'
export const sessionOf = (role: Role) => `test-results/session-${role}.json`

/** A page of its own for one role, as if that person sat at another computer. */
export async function pageFor(browser: Browser, role: Role): Promise<Page> {
  const context = await browser.newContext({ storageState: sessionOf(role) })
  return context.newPage()
}

/** Starts a workflow with a file and returns the address of the run. */
export async function startWithDocument(page: Page, workflow: string, file: string) {
  await page.goto('/workflows')
  await page
    .getByRole('listitem')
    .filter({ has: page.getByRole('link', { name: workflow, exact: true }) })
    .getByRole('button', { name: 'Start' })
    .click()
  await page.getByLabel('Document').setInputFiles(file)
  await page.getByRole('button', { name: 'Start run' }).click()
  // Another test may have used the same file, and then the page asks.
  const again = page.getByRole('button', { name: 'Start anyway' })
  await expect(again.or(page.getByRole('button', { name: 'Cancel run' }))).toBeVisible()
  if (await again.isVisible()) await again.click()
  await expect(page).toHaveURL(/\/runs\/[0-9a-f-]{36}/)
  return new URL(page.url()).pathname
}
