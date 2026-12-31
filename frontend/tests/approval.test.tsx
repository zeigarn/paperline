import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import { open, person, problem, signedIn } from './app'
import { approval } from './data'

const asApprover = { 'GET /api/v1/auth/me': signedIn('approver') }

test('only values of a model are marked, and only while nobody has decided', async () => {
  const { container, unmount } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval(),
  })
  const values = await screen.findByRole('region', { name: 'Values to decide about' })
  const marked = () => [...container.querySelectorAll('dd mark')].map((item) => item.textContent)
  expect(within(values).getByText('The door is broken')).toBeVisible()
  expect(marked()).toEqual(['repairs'])
  unmount()

  const decided = approval({ status: 'approved', decided_by: person, decided_at: '2026-12-01' })
  const after = open('/approvals/a1', { ...asApprover, 'GET /api/v1/approvals/a1': decided })
  await screen.findByRole('region', { name: 'Values to decide about' })
  expect(after.container.querySelectorAll('mark')).toHaveLength(0)
})

test('every cell of a list from a model is marked', async () => {
  const { container } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({
      fields: [
        {
          key: 'lines',
          label: 'Lines',
          value: [{ text: 'Paper', amount: '1640.00', paid: false, note: null }],
          from_ai: true,
        },
      ],
    }),
  })
  expect(await screen.findByText('1640.00')).toBeVisible()
  const marked = [...container.querySelectorAll('td mark')].map((mark) => mark.textContent)
  expect(marked).toEqual(['Paper', '1640.00', 'No'])
})

test('a decision names the hash of the values on the page', async () => {
  const sent: unknown[] = []
  const { user } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval(),
    'POST /api/v1/approvals/a1/decision': (body) => {
      sent.push(body)
      return approval({ status: 'approved', decided_by: person, decided_at: '2026-12-01' })
    },
  })
  await user.click(await screen.findByRole('button', { name: 'Approve these values' }))
  expect(await screen.findByText(/^by Olive Example/)).toBeVisible()
  expect(sent).toEqual([{ decision: 'approved', comment: '', payload_hash: 'f'.repeat(64) }])
  expect(screen.queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument()
})

test('a rejection needs a reason', async () => {
  const sent: unknown[] = []
  const { user } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval(),
    'POST /api/v1/approvals/a1/decision': (body) => {
      sent.push(body)
      return approval({ status: 'rejected', comment: 'Wrong topic' })
    },
  })
  await user.click(await screen.findByRole('button', { name: 'Reject' }))
  expect(screen.getByLabelText('Comment')).toBeInvalid()
  expect(screen.getByText('Explain why you reject the request.')).toBeVisible()
  expect(sent).toEqual([])

  await user.type(screen.getByLabelText('Comment'), 'Wrong topic')
  await user.click(screen.getByRole('button', { name: 'Reject' }))
  await waitFor(() => expect(sent).toHaveLength(1))
})

test('a decision that somebody else already made can be loaded', async () => {
  let current = approval()
  const { user } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': () => current,
    'POST /api/v1/approvals/a1/decision': problem(409, 'Somebody has already decided.'),
  })
  await user.click(await screen.findByRole('button', { name: 'Approve these values' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Somebody has already decided.')

  current = approval({ status: 'rejected', comment: 'Not ours' })
  await user.click(within(alert).getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('Not ours')).toBeVisible()
})

test('the person who started the run sees no buttons', async () => {
  open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({ can_decide: false }),
  })
  expect(await screen.findByText(/somebody else has to decide/)).toBeVisible()
  expect(screen.queryByRole('button', { name: /Approve/ })).not.toBeInTheDocument()
})

test('text of a document never becomes markup', async () => {
  const hostile = '<img src=x onerror="alert(1)"> Total 5'
  const { container } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({
      fields: [{ key: 'supplier', label: 'Supplier', value: hostile, from_ai: true }],
      document: {
        id: 'd1',
        filename: 'note.txt',
        media_type: 'text/plain',
        size_bytes: 40,
        sha256: '0'.repeat(64),
        created_at: '2026-12-01',
      },
      document_text: hostile,
    }),
  })
  expect(await screen.findAllByText(hostile)).toHaveLength(2)
  expect(container.querySelector('img')).toBeNull()
})
