import { screen, waitFor, within } from '@testing-library/react'
import { beforeAll, beforeEach, expect, test, vi } from 'vitest'
import type { Schemas } from '../src/api/client'
import { open, problem, signedIn } from './app'
import type { Routes } from './app'
import { graph, version, workflow } from './data'

const administrator = {
  ...signedIn('operator'),
  permissions: ['workflow:read', 'workflow:edit', 'workflow:publish', 'run:read'],
}
const draft = (values: Partial<Schemas['DraftOut']> = {}) => ({
  graph,
  revision: 3,
  issues: [],
  ...values,
})

/**
 * The application loads the editor and its large library only when somebody opens it. In a test, the
 * first `findBy` would then measure how fast this computer reads and compiles files, and not what the
 * page does. So the part is loaded before, and every test waits only for the page itself.
 */
beforeAll(() => import('../src/features/editor/EditorPage'))

/** jsdom has no layout, so the tests use the list. The browser tests use the picture. */
beforeEach(() => vi.stubGlobal('matchMedia', () => ({ matches: false })))
Element.prototype.scrollIntoView = () => undefined

const edit = (routes: Routes = {}) =>
  open('/workflows/w1/edit', {
    'GET /api/v1/auth/me': administrator,
    'GET /api/v1/workflows/w1': workflow,
    'GET /api/v1/workflows/w1/draft': draft(),
    'POST /api/v1/workflows/w1/draft/validate': [],
    'GET /api/v1/node-types': [],
    'GET /api/v1/workflows/w1/versions': [version],
    'GET /api/v1/workflows/w1/versions/1': version,
    ...routes,
  })

const inList = async (name: RegExp) =>
  within(await screen.findByRole('list', { name: 'Steps' })).getByRole('button', { name })

async function rename(user: ReturnType<typeof edit>['user'], text: string) {
  await user.click(await inList(/^Find the topic/))
  const input = screen.getByLabelText('Name of the step')
  await user.clear(input)
  await user.type(input, text)
}

test('a change is saved with the revision that was opened, and can be undone', async () => {
  const saved: { match: string | null; body: Schemas['Graph'] }[] = []
  const { user } = edit({
    'PUT /api/v1/workflows/w1/draft': (body, request) => {
      saved.push({ match: request.headers.get('if-match'), body: body as Schemas['Graph'] })
      return draft({ revision: 4 })
    },
  })
  await rename(user, 'Sort')
  expect(screen.getByText('Not saved yet')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findAllByText(/saved/i)).not.toHaveLength(0)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled())
  expect(saved[0]?.match).toBe('"3"')
  expect(saved[0]?.body.nodes?.[1]?.name).toBe('Sort')

  await user.click(screen.getByRole('button', { name: 'Undo' }))
  await user.click(screen.getByRole('button', { name: 'Undo' }))
  expect(await inList(/^Find the topic/)).toBeVisible()
})

test('a draft that somebody else changed is not overwritten without asking', async () => {
  const matches: (string | null)[] = []
  let revision = 3
  const { user } = edit({
    'GET /api/v1/workflows/w1/draft': () => draft({ revision }),
    'PUT /api/v1/workflows/w1/draft': (_, request) => {
      matches.push(request.headers.get('if-match'))
      return request.headers.get('if-match') === '"3"'
        ? problem(412, 'Somebody else has changed this draft.')
        : draft({ revision: 8 })
    },
  })
  await rename(user, 'Mine')
  revision = 7
  await user.click(screen.getByRole('button', { name: 'Save' }))
  const dialog = await screen.findByRole('dialog', { name: /Somebody else/ })
  expect(matches).toEqual(['"3"'])
  await user.click(within(dialog).getByRole('button', { name: 'Replace it with mine' }))
  await waitFor(() => expect(matches).toEqual(['"3"', '"7"']))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

test('a problem is shown at its field and prevents publishing', async () => {
  const issue: Schemas['Issue'] = {
    code: 'INVALID_SETTINGS',
    severity: 'error',
    message: '“Find the topic”: Choose a value.',
    node_ids: ['topic'],
    path: ['source', '$ref'],
  }
  const { user } = edit({
    'GET /api/v1/workflows/w1/draft': draft({ issues: [issue] }),
    'POST /api/v1/workflows/w1/draft/validate': [issue],
  })
  await user.click(await screen.findByRole('button', { name: '1 problem' }))
  await user.click(screen.getByRole('button', { name: /Choose a value/ }))
  expect(screen.getByLabelText('Text to read')).toBeInvalid()

  await user.click(screen.getByRole('button', { name: 'Publish' }))
  const dialog = screen.getByRole('dialog', { name: 'Publish version 2' })
  expect(within(dialog).getByText('One problem has to be solved first.')).toBeVisible()
  expect(within(dialog).queryByRole('button', { name: /Publish/ })).not.toBeInTheDocument()
})

test('publishing saves the draft first and sends its new revision', async () => {
  const sent: unknown[] = []
  const { user } = edit({
    'PUT /api/v1/workflows/w1/draft': draft({ revision: 4 }),
    'POST /api/v1/workflows/w1/versions': (body) => {
      sent.push(body)
      return { ...version, version_number: 2 }
    },
  })
  await rename(user, 'Sort')
  await user.click(screen.getByRole('button', { name: 'Publish' }))
  await user.type(screen.getByLabelText(/What has changed/), 'Better name')
  const button = screen.getByRole('button', { name: 'Publish version 2' })
  await waitFor(() => expect(button).toBeEnabled())
  await user.click(button)
  expect(await screen.findByText('Version 2 published')).toBeVisible()
  expect(sent).toEqual([{ revision: 4, note: 'Better name' }])
  expect(await screen.findByRole('heading', { name: 'Published versions' })).toBeVisible()
})

test('leaving with unsaved changes asks first', async () => {
  const { user } = edit()
  await rename(user, 'Sort')
  await user.click(screen.getByRole('link', { name: 'Runs' }))
  const dialog = await screen.findByRole('dialog', { name: 'Save your changes?' })
  await user.click(within(dialog).getByRole('button', { name: 'Keep editing' }))
  expect(screen.getByLabelText('Name of the step')).toHaveValue('Sort')

  await user.click(screen.getByRole('link', { name: 'Runs' }))
  await user.click(await screen.findByRole('button', { name: 'Discard changes' }))
  expect(await screen.findByRole('heading', { name: 'Runs' })).toBeVisible()
})

test('steps can be added and connected without a mouse', async () => {
  const { user } = edit({
    'GET /api/v1/workflows/w1/draft': draft({ graph: { schema_version: 1, nodes: [], edges: [] } }),
  })
  for (const name of ['Manual start', 'Classify', 'Approval']) {
    await user.click(await screen.findByRole('button', { name: 'Add step' }))
    await user.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: new RegExp(`^${name}`) }),
    )
  }
  await user.click(await inList(/^Classify/))
  await user.selectOptions(screen.getByLabelText('Connect No usable answer to'), 'Approval')
  const list = await inList(/^Classify/)
  expect(list).toHaveTextContent('Next: Approval')
  expect(list).toHaveTextContent('No usable answer: Approval')
})

test('the values that identify a case are chosen, and a removed one is forgotten', async () => {
  const value = (key: string, label: string) => ({
    key,
    label,
    value: { $ref: 'nodes.start.output.message' },
  })
  const saved: Schemas['Graph'][] = []
  const [start] = graph.nodes ?? []
  if (!start) throw new Error('The example has no first step.')
  const { user } = edit({
    'GET /api/v1/workflows/w1/draft': draft({
      graph: {
        schema_version: 1,
        nodes: [
          start,
          {
            id: 'person',
            type: 'approval',
            name: 'Check',
            config: { fields: [value('supplier', 'Supplier'), value('number', 'Number')] },
          },
        ],
        edges: [{ source: 'start', port: 'out', target: 'person' }],
      },
    }),
    'PUT /api/v1/workflows/w1/draft': (body) => {
      saved.push(body as Schemas['Graph'])
      return draft({ revision: 4 })
    },
  })
  const save = async (times: number) => {
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(saved).toHaveLength(times))
    return saved.at(-1)?.nodes?.[1]?.config
  }
  await user.click(await inList(/^Check/))
  const unique = screen.getByRole('group', { name: 'Warn if these values were approved before' })
  await user.click(within(unique).getByRole('checkbox', { name: 'Number' }))
  await user.click(within(unique).getByRole('checkbox', { name: 'Supplier' }))
  expect(await save(1)).toMatchObject({ unique_by: ['supplier', 'number'] })

  await user.click(screen.getByRole('button', { name: 'Remove value 2' }))
  expect(await save(2)).toMatchObject({ unique_by: ['supplier'] })
})
