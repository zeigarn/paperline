import { expect, test } from '@playwright/test'
import type { Locator, Page } from '@playwright/test'
import { pageFor } from './support'

/** Presses Tab until the element has the focus, like somebody who has no mouse. */
async function tabTo(page: Page, target: Locator) {
  await expect(target).toBeVisible()
  for (let presses = 0; presses < 80; presses++) {
    if (await target.evaluate((element) => element === document.activeElement)) return
    await page.keyboard.press('Tab')
  }
  throw new Error(`The element cannot be reached with the keyboard: ${String(target)}`)
}

test('a request can be started and decided without a mouse', async ({ browser }) => {
  const customer = `Keyboard ${Date.now()}`
  const operator = await pageFor(browser, 'operator')
  await operator.goto('/')
  await tabTo(operator, operator.getByRole('link', { name: 'Workflows' }))
  await operator.keyboard.press('Enter')
  const triage = operator
    .getByRole('listitem')
    .filter({ has: operator.getByRole('link', { name: 'Support request triage' }) })
  await tabTo(operator, triage.getByRole('button', { name: 'Start' }))
  await operator.keyboard.press('Enter')
  await tabTo(operator, operator.getByLabel('Customer'))
  await operator.keyboard.type(customer)
  await tabTo(operator, operator.getByLabel('Message'))
  await operator.keyboard.type('asdf asdf 12345 ???')
  await tabTo(operator, operator.getByRole('button', { name: 'Start run' }))
  await operator.keyboard.press('Enter')
  await expect(operator.getByText('This step waits for a person.')).toBeVisible()
  const run = new URL(operator.url()).pathname

  const approver = await pageFor(browser, 'approver')
  await approver.goto(run)
  await tabTo(approver, approver.getByRole('link', { name: 'Open the request' }))
  await approver.keyboard.press('Enter')
  await expect(approver.getByText(customer).first()).toBeVisible()
  await tabTo(approver, approver.getByLabel('Comment'))
  await approver.keyboard.type('Decided with the keyboard.')
  await tabTo(approver, approver.getByRole('button', { name: 'Approve these values' }))
  await approver.keyboard.press('Enter')
  await expect(approver.getByText('Decided with the keyboard.')).toBeVisible()
  await expect(operator.getByText('Succeeded', { exact: true }).first()).toBeVisible()
})
