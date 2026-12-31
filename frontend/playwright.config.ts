import { defineConfig, devices } from '@playwright/test'

const channel = process.env.PAPERLINE_BROWSER_CHANNEL
const desktop = { width: 1440, height: 900 }

// The tests need a running application with demo data: docker compose --profile demo up
export default defineConfig({
  testDir: './e2e',
  outputDir: './test-results',
  timeout: 45_000,
  expect: { timeout: 15_000 },
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 3,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.PAPERLINE_URL ?? 'http://localhost:8088',
    actionTimeout: 10_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'setup', testMatch: 'sign-in.setup.ts', use: { channel } },
    {
      name: 'desktop',
      dependencies: ['setup'],
      use: { ...devices['Desktop Chrome'], channel, viewport: desktop },
    },
    {
      name: 'dark',
      dependencies: ['setup'],
      testMatch: 'pages.spec.ts',
      use: {
        ...devices['Desktop Chrome'],
        channel,
        viewport: desktop,
        colorScheme: 'dark',
      },
    },
    {
      name: 'mobile',
      dependencies: ['setup'],
      testMatch: 'pages.spec.ts',
      use: { ...devices['Pixel 7'], channel },
    },
    {
      name: 'firefox',
      dependencies: ['setup'],
      use: { ...devices['Desktop Firefox'], viewport: desktop },
    },
    {
      name: 'webkit',
      dependencies: ['setup'],
      // Safari stops at links only with Option+Tab or with a setting, and this browser cannot do either.
      testIgnore: 'keyboard.spec.ts',
      use: { ...devices['Desktop Safari'], viewport: desktop },
    },
    {
      name: 'turkish',
      dependencies: ['setup'],
      testMatch: 'pages.spec.ts',
      use: {
        ...devices['Desktop Chrome'],
        channel,
        viewport: desktop,
        locale: 'tr-TR',
      },
    },
    {
      name: 'turkish mobile',
      dependencies: ['setup'],
      testMatch: 'pages.spec.ts',
      use: { ...devices['Pixel 7'], channel, locale: 'tr-TR', colorScheme: 'dark' },
    },
  ],
})
