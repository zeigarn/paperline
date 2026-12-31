import { screen, within } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { open, person, problem, signedIn } from './app'
import type { Routes } from './app'
import { auditEvent, destination, system, user, worker } from './data'

const admin: Routes = { 'GET /api/v1/auth/me': signedIn('administrator') }

afterEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.appearance
})

test('only an administrator sees more than the own account', async () => {
  open('/settings', {})
  expect(await screen.findByText('Starts workflows, edits drafts and reads records.')).toBeVisible()
  expect(screen.queryByRole('link', { name: 'People' })).toBeNull()
})

test('the password form shows the reason next to the field and is empty afterwards', async () => {
  let answer: Response | null = problem(422, 'The request is not valid.', {
    issues: [{ path: ['body', 'new_password'], message: 'Too short.' }],
  })
  const { user: person } = open('/settings', { 'POST /api/v1/auth/password': () => answer })
  await person.type(await screen.findByLabelText('Current password'), 'old password 123')
  await person.type(screen.getByLabelText('New password'), 'short')
  await person.click(screen.getByRole('button', { name: 'Change password' }))
  expect(await screen.findByText('Too short.')).toBeVisible()
  expect(screen.getByLabelText('New password')).toBeInvalid()

  answer = null
  await person.type(screen.getByLabelText('New password'), ' but longer now')
  await person.click(screen.getByRole('button', { name: 'Change password' }))
  expect(await screen.findByText('Password changed')).toBeVisible()
  expect(screen.getByLabelText('Current password')).toHaveValue('')
  expect(screen.getByLabelText('New password')).toHaveValue('')
})

test('the appearance is kept in this browser', async () => {
  const first = open('/settings', {})
  await first.user.click(await screen.findByRole('button', { name: 'Dark' }))
  expect(document.documentElement.dataset.appearance).toBe('dark')
  first.unmount()

  const { user } = open('/settings', {})
  expect(await screen.findByRole('button', { name: 'Dark', pressed: true })).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Like the system' }))
  expect(document.documentElement.dataset.appearance).toBeUndefined()
})

test('a person is added with the chosen roles', async () => {
  const sent: unknown[] = []
  const page = open('/settings/people', {
    ...admin,
    'GET /api/v1/users': [user()],
    'POST /api/v1/users': (body) => {
      sent.push(body)
      return user({ id: 'u3' })
    },
  })
  await page.user.click(await screen.findByRole('button', { name: 'Add person' }))
  const dialog = screen.getByRole('dialog', { name: 'Add person' })
  await page.user.type(within(dialog).getByLabelText('Name'), 'Kim Example')
  await page.user.type(within(dialog).getByLabelText('Email'), 'kim@example.test')
  await page.user.type(within(dialog).getByLabelText('First password'), 'a long password')
  await page.user.click(within(dialog).getByRole('checkbox', { name: /Operator/ }))
  expect(within(dialog).getByText('Choose at least one role.')).toBeVisible()
  expect(within(dialog).getByRole('button', { name: 'Add person' })).toBeDisabled()
  await page.user.click(within(dialog).getByRole('checkbox', { name: /Approver/ }))
  await page.user.click(within(dialog).getByRole('button', { name: 'Add person' }))
  expect(await screen.findByText('Kim Example was added')).toBeVisible()
  expect(sent).toEqual([
    {
      display_name: 'Kim Example',
      email: 'kim@example.test',
      password: 'a long password',
      roles: ['approver'],
    },
  ])
})

test('a person can be switched off, but not the own account', async () => {
  const sent: unknown[] = []
  const page = open('/settings/people', {
    ...admin,
    'GET /api/v1/users': [user(), user({ ...person, roles: ['administrator'] })],
    'PATCH /api/v1/users/u2': (body) => {
      sent.push(body)
      return user({ is_active: false })
    },
  })
  await page.user.click(await screen.findByRole('button', { name: 'Change Olive Example' }))
  const own = screen.getByRole('dialog', { name: 'Olive Example' })
  expect(within(own).queryByRole('switch')).toBeNull()
  expect(within(own).getByRole('checkbox', { name: /Administrator/ })).toBeDisabled()
  await page.user.click(within(own).getByText('Close'))

  await page.user.click(screen.getByRole('button', { name: 'Change Sam Example' }))
  await page.user.click(screen.getByRole('switch', { name: /Can sign in/ }))
  await page.user.click(screen.getByRole('button', { name: 'Save changes' }))
  expect(await screen.findByText('Changes saved')).toBeVisible()
  // No new password was typed, so none is sent.
  expect(sent).toEqual([{ display_name: 'Sam Example', roles: ['operator'], is_active: false }])
})

test('a destination can be tested, paused and added', async () => {
  const sent: unknown[] = []
  const page = open('/settings/destinations', {
    ...admin,
    'GET /api/v1/destinations': [destination],
    'POST /api/v1/destinations/d1/test': {
      delivered: false,
      message: 'accounting.example.test could not be reached.',
    },
    'PATCH /api/v1/destinations/d1': (body) => {
      sent.push(body)
      return { ...destination, is_active: false }
    },
    'POST /api/v1/destinations': problem(422, 'The address must begin with https://.', {
      code: 'ADDRESS_REFUSED',
      issues: [{ path: ['url'], message: 'The address must begin with https://.' }],
    }),
  })
  await page.user.click(await screen.findByRole('button', { name: 'Send a test to Accounting' }))
  expect(await screen.findByText('accounting.example.test could not be reached.')).toBeVisible()
  await page.user.click(screen.getByRole('switch', { name: 'Send to Accounting' }))
  expect(await screen.findByText('Accounting is paused')).toBeVisible()
  expect(sent).toEqual([{ is_active: false }])

  await page.user.click(screen.getByRole('button', { name: 'Add destination' }))
  const dialog = screen.getByRole('dialog', { name: 'Add destination' })
  await page.user.type(within(dialog).getByLabelText('Name'), 'Old system')
  await page.user.clear(within(dialog).getByLabelText('Address'))
  await page.user.type(within(dialog).getByLabelText('Address'), 'http://old.example.test')
  await page.user.click(within(dialog).getByRole('button', { name: 'Add destination' }))
  expect(await within(dialog).findByText('The address must begin with https://.')).toBeVisible()
  expect(within(dialog).getByLabelText('Address')).toBeInvalid()
})

test('the system page says it clearly if no worker is left', async () => {
  open('/settings/system', {
    ...admin,
    'GET /api/v1/system/status': system({
      workers: [worker({ is_alive: false })],
      queue: { due: 3, oldest_due_seconds: 75, delayed: 1, running: 0 },
      private_webhook_hosts: ['receiver:9000'],
    }),
  })
  expect(await screen.findByText('No worker is running.')).toBeVisible()
  expect(screen.getByText(/Lost since/)).toBeVisible()
  expect(screen.getByText('3, the oldest for 1 min 15 s')).toBeVisible()
  expect(screen.getByText('receiver:9000')).toBeVisible()
})

test('the activity is written in sentences and links to what was changed', async () => {
  const actions: (string | null)[] = []
  const events = [
    auditEvent({
      id: 5,
      action: 'approval.rejected',
      target_type: 'approval',
      target_name: 'Support',
      run_id: 'r1',
    }),
    auditEvent({
      id: 4,
      action: 'workflow.published',
      target_type: 'workflow',
      target_id: 'w1',
      target_name: 'Support',
      details: { version: 3 },
    }),
    auditEvent({
      id: 3,
      action: 'user.updated',
      target_name: 'Sam Example',
      details: { roles: ['approver', 'operator'], is_active: false },
    }),
    auditEvent({ id: 2, actor: null, action: 'user.created', target_name: 'Sam Example' }),
    auditEvent({ id: 1, action: 'something.new', target_name: null }),
  ]
  const page = open('/settings/activity', {
    ...admin,
    'GET /api/v1/audit-events': (_, request) => {
      actions.push(new URL(request.url).searchParams.get('action'))
      return { items: events, next_cursor: null }
    },
  })
  const day = await screen.findByRole('region', { name: 'Tuesday, 1 December 2026' })
  const lines = within(day)
    .getAllByRole('listitem')
    .map((item) => item.querySelector('p')?.textContent)
  expect(lines).toEqual([
    'Olive Example rejected values of Support',
    'Olive Example published version 3 of Support',
    'Olive Example changed Sam Example (roles: Approver, Operator, switched off)',
    'The installation added Sam Example',
    'Olive Example something.new something that no longer exists',
  ])
  const links = within(day).getAllByRole('link', { name: 'Support' })
  expect(links.map((link) => link.getAttribute('href'))).toEqual(['/runs/r1', '/workflows/w1'])
  await page.user.click(screen.getByRole('button', { name: 'Decisions' }))
  await expect.poll(() => actions).toEqual([null, 'approval.'])
})
