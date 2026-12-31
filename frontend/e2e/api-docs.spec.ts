import { expect, test } from '@playwright/test'

test('the description of the API needs nothing from another server', async ({ page, baseURL }) => {
  const foreign: string[] = []
  const problems: string[] = []
  page.on('request', (request) => {
    const { origin, protocol } = new URL(request.url())
    if (protocol.startsWith('http') && origin !== new URL(baseURL ?? '').origin)
      foreign.push(request.url())
  })
  page.on('console', (message) => {
    if (message.type() === 'error') problems.push(message.text())
  })
  await page.goto('/api/docs')
  await expect(page.getByRole('heading', { name: /^Paperline/ })).toBeVisible()
  await expect(page.getByText('/api/v1/approvals/{approval_id}/decision')).toBeVisible()
  expect(foreign).toEqual([])
  expect(problems).toEqual([])
})
