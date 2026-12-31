import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import { open, person, problem, signedIn } from './app'
import { approval, shown, similar } from './data'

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
        shown({
          label: 'Lines',
          value: [{ text: 'Paper', amount: '1640.00', paid: false, note: null }],
          from_ai: true,
        }),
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
  expect(sent).toEqual([
    { decision: 'approved', comment: '', payload_hash: 'f'.repeat(64), confirmed_repeats: [] },
  ])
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
      fields: [shown({ key: 'supplier', label: 'Supplier', value: hostile, from_ai: true })],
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

test('what happens after a "no" is shown apart from what happens after a "yes"', async () => {
  open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({
      consequences_of_rejection: [{ step: 'Keep the refused', kind: 'record', target: 'refused' }],
    }),
  })
  const after = async (title: string) => {
    const heading = await screen.findByRole('heading', { name: title })
    return within(heading.parentElement ?? document.body)
  }
  const yes = await after('After an approval')
  expect(yes.getByText(/“Tell accounting” sends values to Books/)).toBeVisible()
  expect(yes.queryByText(/refused/)).not.toBeInTheDocument()
  const no = await after('After a rejection')
  expect(no.getByText('“Keep the refused” saves values in Refused')).toBeVisible()
  expect(no.queryByText(/sends/)).not.toBeInTheDocument()
})

test('a decision without any effect says so', async () => {
  open('/approvals/a1', { ...asApprover, 'GET /api/v1/approvals/a1': approval() })
  const no = await screen.findByRole('heading', { name: 'After a rejection' })
  expect(no.parentElement).toHaveTextContent('Nothing is saved and nothing is sent.')
})

test('the result of a rule about proposals is not shown as if it were certain', async () => {
  open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({
      fields: [
        shown({ key: 'customer', label: 'Customer', value: 'Blue Door' }),
        shown({ key: 'checks', label: 'Checks', value: 'All checks passed.', depends_on_ai: true }),
      ],
    }),
  })
  const checks = await screen.findByText('All checks passed.')
  expect(checks.closest('dd')).toHaveTextContent('Follows from marked values')
  expect(screen.getByText('Blue Door').closest('dd')).not.toHaveTextContent('Follows from')
})

const invoice = {
  fields: [
    shown({ key: 'supplier', label: 'Supplier', value: 'Aurora', from_ai: true }),
    shown({ key: 'number', label: 'Invoice number', value: 'A-17', from_ai: true }),
  ],
  unique_by: ['supplier', 'number'],
  compared: true,
}

test('approving the same case again needs a look at the earlier run and a reason', async () => {
  const sent: unknown[] = []
  const { user } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({
      ...invoice,
      similar: [
        similar(),
        similar({ approval_id: 'a9', status: 'rejected', effects: [], needs_confirmation: false }),
      ],
    }),
    'POST /api/v1/approvals/a1/decision': (body) => {
      sent.push(body)
      return approval({
        ...invoice,
        status: 'approved',
        decided_by: person,
        decided_at: '2026-12-01',
      })
    },
  })
  const warning = await screen.findByRole('region', { name: 'This was already approved once' })
  expect(warning).toHaveTextContent('Another file with the same “Supplier” and “Invoice number”')
  expect(warning).toHaveTextContent('approved by Sam Example')
  expect(warning).toHaveTextContent('Its values were saved and were sent.')
  expect(within(warning).getByRole('link', { name: 'See this run' })).toHaveAttribute(
    'href',
    '/runs/r0',
  )
  expect(warning).not.toHaveTextContent('rejected')

  const approve = screen.getByRole('button', { name: 'Approve these values' })
  await user.click(approve)
  const box = screen.getByRole('checkbox', { name: /this has to happen again/ })
  expect(box).toBeInvalid()
  expect(screen.getByLabelText('Comment')).toBeInvalid()
  await user.click(box)
  await user.click(approve)
  expect(screen.getByText('Explain why this is approved again.')).toBeVisible()
  expect(sent).toEqual([])

  await user.type(screen.getByLabelText('Comment'), 'The first payment came back')
  await user.click(approve)
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]).toMatchObject({ decision: 'approved', confirmed_repeats: ['a0'] })
})

test('an earlier approval that appears later has to be confirmed too', async () => {
  let current = approval({ ...invoice, similar: [similar()] })
  const { user } = open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': () => current,
    'POST /api/v1/approvals/a1/decision': problem(409, 'The same case was approved in between.'),
  })
  await user.click(await screen.findByRole('checkbox'))
  await user.type(screen.getByLabelText('Comment'), 'A second delivery')
  await user.click(screen.getByRole('button', { name: 'Approve these values' }))
  current = approval({
    ...invoice,
    similar: [similar(), similar({ approval_id: 'a8', run_id: 'r8' })],
  })
  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('region', { name: /approved 2 times/ })).toBeVisible()
  expect(screen.getByRole('checkbox', { name: /all 2 earlier runs/ })).not.toBeChecked()
  expect(screen.getByLabelText('Comment')).toHaveValue('A second delivery')
})

test('a missing value that would identify the case is not hidden', async () => {
  open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({ ...invoice, compared: false }),
  })
  expect(await screen.findByText(/a value is missing.*Nothing was compared/)).toBeVisible()
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
})

test('a run with two approvals counts once', async () => {
  open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({ similar: [similar(), similar({ approval_id: 'a8' })] }),
  })
  expect(
    await screen.findByRole('region', { name: 'This was already approved once' }),
  ).toBeVisible()
  expect(screen.getByRole('checkbox', { name: /looked at the earlier run,/ })).toBeVisible()
})

test('a decision changes the warning of a request that was opened before', async () => {
  let decided = false
  const waiting = similar({ status: 'pending', effects: [], needs_confirmation: false })
  const second = { id: 'a2', step: 'The second one' }
  const { user } = open('/approvals/a2', {
    ...asApprover,
    'GET /api/v1/approvals': () => ({
      items: decided ? [approval(second)] : [approval(), approval(second)],
      next_cursor: null,
    }),
    'GET /api/v1/approvals/a1': approval(),
    'GET /api/v1/approvals/a2': () =>
      approval({ ...second, similar: [decided ? similar() : waiting] }),
    'POST /api/v1/approvals/a1/decision': () => {
      decided = true
      return approval({ status: 'approved', decided_by: person, decided_at: '2026-12-01' })
    },
  })
  await screen.findByText(/waiting for a decision since/)
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()

  await user.click(screen.getByRole('link', { name: /^Approvals/ }))
  await user.click(await screen.findByRole('link', { name: 'Confirm the topic' }))
  await user.click(await screen.findByRole('button', { name: 'Approve these values' }))
  await user.click(await screen.findByRole('link', { name: 'Open requests' }))
  await user.click(await screen.findByRole('link', { name: 'The second one' }))
  expect(await screen.findByRole('checkbox')).not.toBeChecked()
})

test('a failed check is marked whatever its name is, and a value of a model never is', async () => {
  open('/approvals/a1', {
    ...asApprover,
    'GET /api/v1/approvals/a1': approval({
      fields: [
        shown({ key: 'summary', label: 'Result', value: 'The sum is wrong.', failed_check: true }),
        shown({ key: 'check_number', label: 'Check number', value: '4711', from_ai: true }),
      ],
    }),
  })
  const result = (await screen.findByText('The sum is wrong.')).closest('dd')
  expect(within(result ?? document.body).getByLabelText('Not passed')).toBeVisible()
  expect(screen.getByText('4711').closest('mark')).not.toBeNull()
  expect(screen.getAllByLabelText('Not passed')).toHaveLength(1)
})
