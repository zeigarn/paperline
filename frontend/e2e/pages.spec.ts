import { expect, test } from '@playwright/test'
import type { APIRequestContext } from '@playwright/test'
import { sessionOf } from './support'

const axe = 'node_modules/axe-core/axe.min.js'

async function first(request: APIRequestContext, path: string): Promise<string> {
  const body = (await (await request.get(`/api/v1${path}`)).json()) as
    { id: string }[] | { items: { id: string }[] }
  const id = (Array.isArray(body) ? body : body.items)[0]?.id
  if (!id) throw new Error(`There is no demo data for ${path}`)
  return id
}

const PAGES: {
  name: string
  role: 'operator' | 'approver' | 'admin'
  path: string
  id?: string
  end?: string
}[] = [
  { name: 'the overview', role: 'operator', path: '/' },
  { name: 'the overview of an approver', role: 'approver', path: '/' },
  { name: 'the account', role: 'approver', path: '/settings' },
  { name: 'people', role: 'admin', path: '/settings/people' },
  { name: 'destinations', role: 'admin', path: '/settings/destinations' },
  { name: 'the system status', role: 'admin', path: '/settings/system' },
  { name: 'the activity', role: 'admin', path: '/settings/activity' },
  { name: 'runs', role: 'operator', path: '/runs' },
  { name: 'a failed run', role: 'operator', path: '/runs/', id: '/runs?status=failed' },
  { name: 'a waiting run', role: 'operator', path: '/runs/', id: '/runs?status=waiting' },
  { name: 'workflows', role: 'operator', path: '/workflows' },
  { name: 'a workflow', role: 'operator', path: '/workflows/', id: '/workflows' },
  { name: 'the editor', role: 'operator', path: '/workflows/', id: '/workflows', end: '/edit' },
  { name: 'records', role: 'operator', path: '/records' },
  { name: 'approvals', role: 'approver', path: '/approvals' },
  { name: 'an approval', role: 'approver', path: '/approvals/', id: '/approvals' },
]

for (const { name, role, path, id, end = '' } of PAGES)
  test.describe(name, () => {
    test.use({ storageState: sessionOf(role) })
    test('is accessible, fits the screen and reports no error', async ({
      page,
      request,
      locale,
    }) => {
      const problems: string[] = []
      page.on('console', (message) => {
        if (['error', 'warning'].includes(message.type())) problems.push(message.text())
      })
      page.on('pageerror', (error) => problems.push(error.message))

      await page.goto(path + (id ? await first(request, id) : '') + end)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await expect(page.locator('html')).toHaveAttribute('lang', (locale ?? 'en').slice(0, 2))
      await expect(page.getByText(/^Loading|yükleniyor$/)).toHaveCount(0)

      const wider = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      )
      expect(wider).toBeLessThanOrEqual(0)
      expect(problems).toEqual([])

      // Runs in the page as a file, because the content policy does not allow inline scripts.
      await page.evaluate(await import('node:fs').then((fs) => fs.readFileSync(axe, 'utf8')))
      const violations = await page.evaluate(async () => {
        const { axe } = window as unknown as {
          axe: {
            run: (
              where: object,
              options: object,
            ) => Promise<{ violations: { id: string; nodes: { html: string }[] }[] }>
          }
        }
        const result = await axe.run(
          { exclude: [['iframe']] },
          // The only rule of WCAG 2.2, switched off in axe by default
          { rules: { 'target-size': { enabled: true } } },
        )
        return result.violations.map((item) => `${item.id}: ${item.nodes[0]?.html ?? ''}`)
      })
      expect(violations).toEqual([])
    })
  })
