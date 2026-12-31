import { expect, test } from '@playwright/test'
import { pageFor } from './support'

test('an administrator adds a person, who changes the password', async ({ browser }) => {
  const email = `kim.${Date.now()}@paperline.example`
  const admin = await pageFor(browser, 'admin')
  await admin.goto('/settings/people')
  await admin.getByRole('button', { name: 'Add person' }).click()
  const dialog = admin.getByRole('dialog', { name: 'Add person' })
  await dialog.getByLabel('Name').fill('Kim Example')
  await dialog.getByLabel('Email').fill(email)
  await dialog.getByLabel('First password').fill('the first password')
  await dialog.getByRole('button', { name: 'Add person' }).click()
  await expect(admin.getByText('Kim Example was added')).toBeVisible()

  const context = await browser.newContext()
  const kim = await context.newPage()
  await kim.goto('/')
  await kim.getByLabel('Email').fill(email)
  await kim.getByLabel('Password').fill('the first password')
  await kim.getByRole('button', { name: 'Sign in' }).click()
  await kim.getByRole('link', { name: 'Settings' }).click()
  await kim.getByLabel('Current password').fill('the first password')
  await kim.getByLabel('New password').fill('a better password')
  await kim.getByRole('button', { name: 'Change password' }).click()
  await expect(kim.getByText('Password changed')).toBeVisible()

  // Switching the person off ends the session at once.
  const row = admin.getByRole('listitem').filter({ hasText: email })
  await row.getByRole('button', { name: 'Change Kim Example' }).click()
  await admin.getByRole('switch', { name: /Can sign in/ }).click()
  await admin.getByRole('button', { name: 'Save changes' }).click()
  await expect(row.getByText('cannot sign in')).toBeVisible()
  // A page that was not loaded before. The others may answer from memory for a second.
  await kim.getByRole('link', { name: 'Records' }).click()
  await expect(kim.getByRole('button', { name: 'Sign in' })).toBeVisible()
  await context.close()
})

test('a dark page stays dark after it is loaded again', async ({ browser }) => {
  const page = await pageFor(browser, 'operator')
  await page.goto('/settings')
  await page.getByRole('button', { name: 'Dark' }).click()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Dark', pressed: true })).toBeVisible()
  const color = await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme)
  expect(color).toBe('dark')
})

test('the demo receiver answers a signed test message', async ({ browser }) => {
  const admin = await pageFor(browser, 'admin')
  await admin.goto('/settings/destinations')
  await expect(admin.getByText(/^Loading/)).toHaveCount(0)
  const send = admin.getByRole('button', { name: 'Send a test to Demo accounting' })
  test.skip((await send.count()) === 0, 'This installation has no demo receiver.')
  await send.click()
  await expect(admin.getByText(/Demo accounting answered with status 2/)).toBeVisible()
})
