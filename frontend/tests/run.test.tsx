import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { open, problem } from './app'
import { attempt, graph, run, step, version, workflow } from './data'

const failed = run({
  status: 'failed',
  error_node_id: 'topic',
  error_message: 'The model did not answer.',
  nodes: [
    step({ output: { message: 'Hello' } }),
    step({
      node_id: 'topic',
      name: 'Find the topic',
      type: 'ai.classify',
      status: 'failed',
      output: null,
      error_message: 'The model did not answer.',
      attempt_count: 2,
      attempts: [
        attempt({ outcome: 'lease_expired', error_message: 'The worker stopped answering.' }),
        attempt({ attempt_number: 2, outcome: 'failed', worker_id: 'worker-b' }),
      ],
    }),
    step({ node_id: 'person', name: 'Confirm the topic', type: 'approval', status: 'cancelled' }),
  ],
})

test('a failed run opens at the step that failed and shows every attempt', async () => {
  const { user } = open('/runs/r1', { 'GET /api/v1/runs/r1': failed })
  const detail = await screen.findByRole('region', { name: 'Find the topic' })
  expect(within(detail).getByText('2 attempts')).toBeVisible()
  expect(within(detail).getByText('Worker lost')).toBeVisible()
  expect(within(detail).getByText('Worker worker-b')).toBeVisible()

  const steps = screen.getByRole('navigation', { name: 'Steps' })
  expect(within(steps).getByRole('button', { current: 'step' })).toHaveTextContent('Find the topic')
  await user.click(within(steps).getByRole('button', { name: /Request/ }))
  expect(within(screen.getByRole('region', { name: 'Request' })).getByText('Hello')).toBeVisible()
})

test('cancelling asks first', async () => {
  let cancelled = 0
  const { user } = open('/runs/r1', {
    'GET /api/v1/runs/r1': () => run({ status: cancelled ? 'cancelled' : 'running' }),
    'POST /api/v1/runs/r1/cancel': () => {
      cancelled += 1
      return run({ status: 'cancelled' })
    },
  })
  await user.click(await screen.findByRole('button', { name: 'Cancel run' }))
  await user.click(await screen.findByRole('button', { name: 'Keep it running' }))
  expect(cancelled).toBe(0)

  await user.click(screen.getByRole('button', { name: 'Cancel run' }))
  const dialog = screen.getByRole('dialog', { name: 'Cancel this run?' })
  await user.click(within(dialog).getByRole('button', { name: 'Cancel run' }))
  expect(await screen.findByRole('button', { name: 'Run again' })).toBeVisible()
  expect(cancelled).toBe(1)
})

test('a refused start shows the problem at its field, and trying again keeps the key', async () => {
  const keys: (string | null)[] = []
  const { user } = open('/workflows/w1', {
    'GET /api/v1/workflows/w1': workflow,
    'GET /api/v1/workflows/w1/versions': [version],
    'GET /api/v1/workflows/w1/versions/1': { ...version, graph },
    'GET /api/v1/runs/r1': run(),
    'POST /api/v1/workflows/w1/runs': (body, request) => {
      keys.push(request.headers.get('idempotency-key'))
      const { input } = body as { input: Record<string, unknown> }
      return input.amount === 'many'
        ? problem(422, 'Check the input.', {
            issues: [{ path: ['input', 'amount'], message: 'This is not a clear number.' }],
          })
        : run()
    },
  })
  await user.click(await screen.findByRole('button', { name: 'Start' }))
  const dialog = await screen.findByRole('dialog')
  await user.click(await within(dialog).findByRole('button', { name: 'Fill in the example' }))
  expect(within(dialog).getByLabelText('Message')).toHaveValue('Hello')
  await user.type(within(dialog).getByLabelText(/Amount/), 'many')
  await user.click(within(dialog).getByRole('button', { name: 'Start run' }))
  expect(await within(dialog).findByText('This is not a clear number.')).toBeVisible()
  expect(within(dialog).getByLabelText(/Amount/)).toBeInvalid()

  await user.clear(within(dialog).getByLabelText(/Amount/))
  await user.click(within(dialog).getByRole('button', { name: 'Start run' }))
  expect(await screen.findByRole('button', { name: 'Run again' })).toBeVisible()
  expect(keys).toHaveLength(2)
  expect(keys[0]).toBe(keys[1])
})

test('trying again after a lost answer sends the same request and not a second document', async () => {
  const bodies: unknown[] = []
  const keys: (string | null)[] = []
  let uploads = 0
  // The test environment cannot send the content of a file.
  vi.spyOn(FormData.prototype, 'append').mockImplementation(() => undefined)
  const { user } = open('/workflows', {
    'GET /api/v1/workflows': [{ ...workflow, trigger: 'trigger.document' }],
    'GET /api/v1/workflows/w1/versions/1': {
      ...version,
      graph: { nodes: [{ id: 'start', type: 'trigger.document', name: 'Invoice' }], edges: [] },
    },
    'POST /api/v1/documents': () => ({ id: `d${++uploads}`, used_in: [] }),
    'POST /api/v1/workflows/w1/runs': (body, request) => {
      bodies.push(body)
      keys.push(request.headers.get('idempotency-key'))
      return bodies.length === 1 ? problem(502, 'The answer was lost.') : run()
    },
    'GET /api/v1/runs/r1': run(),
  })
  await user.click(await screen.findByRole('button', { name: /^Start/ }))
  const file = new File(['Total 5'], 'invoice.txt', { type: 'text/plain' })
  await user.upload(await screen.findByLabelText('Document'), file)
  // The test browser does not see the file as input of a required field, so it would not send.
  const send = () => fireEvent.submit(screen.getByLabelText('Document').closest('form') ?? document)
  send()
  expect(await screen.findByText('The answer was lost.')).toBeVisible()
  send()
  await waitFor(() => expect(bodies).toHaveLength(2))
  expect(uploads).toBe(1)
  expect(bodies[1]).toEqual(bodies[0])
  expect(keys[1]).toBe(keys[0])
})

test('a file that another run has used starts only after a second click', async () => {
  let started = 0
  let uploads = 0
  vi.spyOn(FormData.prototype, 'append').mockImplementation(() => undefined)
  const { user } = open('/workflows', {
    'GET /api/v1/workflows': [{ ...workflow, trigger: 'trigger.document' }],
    'GET /api/v1/workflows/w1/versions/1': {
      ...version,
      graph: { nodes: [{ id: 'start', type: 'trigger.document', name: 'Invoice' }], edges: [] },
    },
    'POST /api/v1/documents': () => ({
      id: `d${++uploads}`,
      used_in: [
        { run_id: 'r7', workflow: 'Invoices', status: 'succeeded', created_at: '2026-12-01' },
      ],
    }),
    'POST /api/v1/workflows/w1/runs': () => {
      started += 1
      return run()
    },
    'GET /api/v1/runs/r1': run(),
  })
  await user.click(await screen.findByRole('button', { name: /^Start/ }))
  const file = new File(['Total 5'], 'invoice.txt', { type: 'text/plain' })
  await user.upload(await screen.findByLabelText('Document'), file)
  const send = () => fireEvent.submit(screen.getByLabelText('Document').closest('form') ?? document)
  send()
  expect(await screen.findByText('This file was already used in another run')).toBeVisible()
  expect(screen.getByRole('link', { name: /^Invoices/ })).toHaveAttribute('href', '/runs/r7')
  expect(screen.getByRole('button', { name: 'Start anyway' })).toBeVisible()
  expect(started).toBe(0)
  send()
  await waitFor(() => expect(started).toBe(1))
  expect(uploads).toBe(1)
})

test('repeating a run that has sent something asks first', async () => {
  let repeated = 0
  const { user } = open('/runs/r1', {
    'GET /api/v1/runs/r1': run({
      nodes: [step({}), step({ node_id: 'tell', type: 'webhook.send', attempt_count: 1 })],
      same_document: [
        { run_id: 'r7', workflow: 'Old', status: 'failed', created_at: '2026-12-01' },
      ],
    }),
    'POST /api/v1/runs/r1/rerun': () => {
      repeated += 1
      return run({ id: 'r2' })
    },
    'GET /api/v1/runs/r2': run({ id: 'r2', status: 'running' }),
  })
  expect(await screen.findByText('Another run used exactly the same file')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Run again' }))
  const dialog = screen.getByRole('dialog', { name: 'Do all of this again?' })
  expect(dialog).toHaveTextContent('This run has sent values to another system.')
  expect(repeated).toBe(0)
  await user.click(within(dialog).getByRole('button', { name: 'Run again' }))
  expect(await screen.findByRole('button', { name: 'Cancel run' })).toBeVisible()
  expect(repeated).toBe(1)
})
