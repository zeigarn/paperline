import { expect, test } from '@playwright/test'
import { PASSWORD, ROLES, sessionOf } from './support'

for (const role of ROLES)
  test(`sign in as ${role}`, async ({ page }) => {
    await page.goto('/')
    await page.getByLabel('Email').fill(`${role}@paperline.example`)
    await page.getByLabel('Password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
    await page.context().storageState({ path: sessionOf(role) })
  })
