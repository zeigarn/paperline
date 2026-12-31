import { expect, test } from '@playwright/test'
import { pageFor, startWithDocument } from './support'

const AURORA = '../samples/invoices/invoice-aurora.pdf'

test('an invoice goes from the upload over a decision to a record', async ({ browser }) => {
  const operator = await pageFor(browser, 'operator')
  const run = await startWithDocument(operator, 'Invoice approval', AURORA)
  await expect(operator.getByText('This step waits for a person.')).toBeVisible()
  await expect(operator.getByRole('link', { name: 'Open the request' })).toHaveCount(0)

  const approver = await pageFor(browser, 'approver')
  await approver.goto(run)
  await approver.getByRole('link', { name: 'Open the request' }).click()
  await expect(approver.locator('iframe')).toHaveAttribute('src', /inline=true/)
  await expect(approver.locator('mark', { hasText: '2056.31' })).toBeVisible()
  await approver.getByRole('button', { name: 'Approve these values' }).click()
  await expect(approver.getByText('by Alba Approver')).toBeVisible()

  await expect(operator.getByText('Succeeded', { exact: true }).first()).toBeVisible()
  // The installation with the demo receiver has one more step, which sends the approved values.
  const sent = operator.getByRole('button', { name: /Tell accounting/ })
  if ((await sent.count()) > 0) await expect(sent).toContainText('succeeded')
  await operator.goto('/records?collection=invoices')
  const id = run.split('/').at(-1) ?? ''
  const row = operator.getByRole('row').filter({ has: operator.locator(`a[href="/runs/${id}"]`) })
  await expect(row).toContainText('2056.31')
})

test('a rejected invoice is not recorded', async ({ browser }) => {
  const operator = await pageFor(browser, 'operator')
  const run = await startWithDocument(operator, 'Invoice approval', AURORA)
  const approver = await pageFor(browser, 'approver')
  await approver.goto(run)
  await approver.getByRole('link', { name: 'Open the request' }).click()
  await approver.getByRole('button', { name: 'Reject' }).click()
  await expect(approver.getByText('Explain why you reject the request.')).toBeVisible()
  await approver.getByLabel('Comment').fill('We never ordered this.')
  await approver.getByRole('button', { name: 'Reject' }).click()
  await expect(approver.getByText('We never ordered this.')).toBeVisible()

  await operator.reload()
  const step = operator.getByRole('button', { name: /Record the invoice/ })
  await expect(step).toContainText('skipped')
})

test('a scan without text fails with a reason', async ({ browser }) => {
  const operator = await pageFor(browser, 'operator')
  await startWithDocument(operator, 'Invoice approval', '../samples/invoices/scan-without-text.pdf')
  await expect(operator.getByRole('status').getByText('no text layer')).toBeVisible()
})
