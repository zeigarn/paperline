import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { pageFor, startWithDocument } from './support'

/** Every browser has an invoice of its own, so that one does not repeat the work of the other. */
const INVOICES: Record<string, { file: string; total: string }> = {
  desktop: { file: '../samples/invoices/invoice-aurora.pdf', total: '2056.31' },
  firefox: { file: '../samples/invoices/invoice-lavanda-it.pdf', total: '1647.00' },
  webkit: { file: '../samples/invoices/invoice-cinar-tr.pdf', total: '48600.00' },
}
const invoiceOf = (project: string) => {
  const invoice = INVOICES[project]
  if (!invoice) throw new Error(`There is no invoice for the browser ${project}`)
  return invoice
}

async function openRequest(page: Page, run: string) {
  await page.goto(run)
  await page.getByRole('link', { name: 'Open the request' }).click()
  await expect(page.getByRole('heading', { name: 'Values to decide about' })).toBeVisible()
}

/** Approves the values, also if an earlier run of these tests has already approved this invoice. */
async function approve(page: Page, reason: string) {
  const repeated = page.getByRole('checkbox', { name: /this has to happen again/ })
  if (await repeated.isVisible()) {
    await repeated.check()
    await page.getByLabel('Comment').fill(reason)
  }
  await page.getByRole('button', { name: 'Approve these values' }).click()
  await expect(page.getByText('by Alba Approver').first()).toBeVisible()
  await expect(page.getByText('Your decision covers')).toHaveCount(0)
}

test('an invoice becomes a record once, and a second time only on purpose', async ({
  browser,
}, info) => {
  const { file, total } = invoiceOf(info.project.name)
  const operator = await pageFor(browser, 'operator')
  const run = await startWithDocument(operator, 'Invoice approval', file)
  await expect(operator.getByText('This step waits for a person.')).toBeVisible()
  await expect(operator.getByRole('link', { name: 'Open the request' })).toHaveCount(0)

  const approver = await pageFor(browser, 'approver')
  await openRequest(approver, run)
  await expect(approver.locator('iframe')).toHaveAttribute('src', /inline=true/)
  await expect(approver.locator('mark', { hasText: total })).toBeVisible()
  await approve(approver, 'The tests ran before.')

  await expect(operator.getByText('Finished', { exact: true }).first()).toBeVisible()
  // The installation with the demo receiver has one more step, which sends the approved values.
  const sent = operator.getByRole('button', { name: /Tell accounting/ })
  if ((await sent.count()) > 0) await expect(sent).toContainText('succeeded')
  await operator.goto('/records?collection=invoices')
  const id = run.split('/').at(-1) ?? ''
  const row = operator.getByRole('row').filter({ has: operator.locator(`a[href="/runs/${id}"]`) })
  await expect(row).toContainText(total)

  // The same invoice arrives again.
  const second = await startWithDocument(operator, 'Invoice approval', file)
  await expect(operator.getByText('This step waits for a person.')).toBeVisible()
  await openRequest(approver, second)
  const warning = approver.getByRole('region', { name: /^This was already approved/ })
  await expect(warning.locator(`a[href="${run}"]`)).toBeVisible()
  await approver.getByRole('button', { name: 'Approve these values' }).click()
  await expect(approver.getByText('Look at the earlier approval first')).toBeVisible()
  await expect(approver.getByText('Explain why this is approved again.')).toBeVisible()
  await approve(approver, 'The first payment came back.')
  await expect(approver.getByText('The first payment came back.')).toBeVisible()
})

test('a rejected invoice is not recorded', async ({ browser }, info) => {
  const { file } = invoiceOf(info.project.name)
  const operator = await pageFor(browser, 'operator')
  const run = await startWithDocument(operator, 'Invoice approval', file)
  await expect(operator.getByText('This step waits for a person.')).toBeVisible()
  const approver = await pageFor(browser, 'approver')
  await openRequest(approver, run)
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
