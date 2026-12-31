import { defineConfig, devices } from '@playwright/test'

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
    channel: process.env.PAPERLINE_BROWSER_CHANNEL,
    actionTimeout: 10_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'setup', testMatch: 'sign-in.setup.ts' },
    {
      name: 'desktop',
      dependencies: ['setup'],
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
    {
      name: 'dark',
      dependencies: ['setup'],
      testMatch: 'pages.spec.ts',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1440, height: 900 },
        colorScheme: 'dark',
      },
    },
    {
      name: 'mobile',
      dependencies: ['setup'],
      testMatch: 'pages.spec.ts',
      use: { ...devices['Pixel 7'] },
    },
  ],
})
