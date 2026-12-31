import { expect, test } from '@playwright/test'
import { pageFor } from './support'

test('a workflow is built in the editor, published and started', async ({ browser }) => {
  const name = `Door requests ${Date.now()}`
  const page = await pageFor(browser, 'admin')
  await page.goto('/workflows')
  await page.getByRole('button', { name: 'New workflow' }).click()
  await page.getByLabel('Name').fill(name)
  await page.getByRole('button', { name: /^Create/ }).click()
  await expect(page.getByText('This workflow is empty')).toBeVisible()

  // Steps from the palette continue from the selected one.
  const palette = page.getByRole('main')
  for (const step of ['Manual start', 'Approval', 'Save record'])
    await palette.getByRole('button', { name: step, exact: true }).click()
  await expect(page.locator('.react-flow__edge')).toHaveCount(2)

  // The rejected requests need a line of their own: drag it from the output to a new step.
  await page.locator('.react-flow__pane').click({ position: { x: 20, y: 160 } })
  await palette.getByRole('button', { name: 'Save record', exact: true }).click()
  const last = page.locator('.react-flow__node').last()
  await page.getByLabel('Name of the step').fill('Keep the rejected ones')
  await page.getByRole('button', { name: 'fit view' }).click()
  await page
    .locator('.react-flow__handle[data-handleid="rejected"]')
    .dragTo(last.locator('.react-flow__handle-top'))
  await expect(page.locator('.react-flow__edge')).toHaveCount(3)

  // What the server finds is shown at the step and prevents publishing.
  await expect(page.getByRole('button', { name: /problem/ })).toBeVisible()
  await page.getByRole('button', { name: 'Add value' }).click()
  await page.getByLabel('Value', { exact: true }).selectOption({ label: 'Message' })
  await expect(page.getByRole('button', { name: /Can be published/ })).toBeVisible()

  await page.getByRole('button', { name: 'Publish', exact: true }).click()
  await page.getByLabel(/What has changed/).fill('First version')
  await page.getByRole('button', { name: 'Publish version 1' }).click()
  await expect(page.getByRole('heading', { name: 'Steps of version 1' })).toBeVisible()
  await expect(page.getByText('Rejected: Keep the rejected ones')).toBeVisible()

  // Building and starting are different roles.
  await expect(page.getByRole('button', { name: 'Start', exact: true })).toHaveCount(0)
  const operator = await pageFor(browser, 'operator')
  await operator.goto(new URL(page.url()).pathname)
  await operator.getByRole('button', { name: 'Start', exact: true }).click()
  await operator.getByLabel('Message').fill('The front door does not close.')
  await operator.getByRole('button', { name: 'Start run' }).click()
  await expect(operator.getByText('This step waits for a person.')).toBeVisible()
})
