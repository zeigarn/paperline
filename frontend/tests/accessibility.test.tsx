import { screen } from '@testing-library/react'
import axe from 'axe-core'
import { expect, test } from 'vitest'
import { open, problem, signedIn } from './app'
import type { Routes } from './app'
import {
  approval,
  auditEvent,
  destination,
  overview,
  run,
  similar,
  step,
  stepNumbers,
  system,
  user,
  version,
  workflow,
} from './data'

const admin = { 'GET /api/v1/auth/me': signedIn('administrator') }

const pages: [string, string, Routes, RegExp | string][] = [
  ['login', '/', { 'GET /api/v1/auth/me': problem(401, 'Sign in first.') }, 'Sign in'],
  [
    'overview',
    '/',
    {
      'GET /api/v1/metrics/overview': overview(),
      'GET /api/v1/metrics/steps': [stepNumbers],
      'GET /api/v1/workflows': [workflow],
      'GET /api/v1/runs': { items: [run()], next_cursor: null },
    },
    'Runs per day',
  ],
  ['account', '/settings', admin, 'Password'],
  ['people', '/settings/people', { ...admin, 'GET /api/v1/users': [user()] }, 'People'],
  [
    'destinations',
    '/settings/destinations',
    { ...admin, 'GET /api/v1/destinations': [destination] },
    'Webhook destinations',
  ],
  ['system', '/settings/system', { ...admin, 'GET /api/v1/system/status': system() }, 'Workers'],
  [
    'activity',
    '/settings/activity',
    { ...admin, 'GET /api/v1/audit-events': { items: [auditEvent({})], next_cursor: null } },
    /December 2026/,
  ],
  ['runs', '/runs', { 'GET /api/v1/runs': { items: [run()], next_cursor: null } }, 'Runs'],
  [
    'run',
    '/runs/r1',
    { 'GET /api/v1/runs/r1': run({ nodes: [step({ output: { message: 'Hello' } })] }) },
    'Support',
  ],
  [
    'approvals',
    '/approvals',
    {
      'GET /api/v1/auth/me': signedIn('approver'),
      'GET /api/v1/approvals': { items: [approval()], next_cursor: null },
    },
    'Approvals',
  ],
  [
    'approval',
    '/approvals/a1',
    { 'GET /api/v1/auth/me': signedIn('approver'), 'GET /api/v1/approvals/a1': approval() },
    'Confirm the topic',
  ],
  [
    'approval of a repeated case',
    '/approvals/a1',
    {
      'GET /api/v1/auth/me': signedIn('approver'),
      'GET /api/v1/approvals/a1': approval({ similar: [similar()], unique_by: ['topic'] }),
    },
    'This was already approved once',
  ],
  ['workflows', '/workflows', { 'GET /api/v1/workflows': [workflow] }, 'Workflows'],
  [
    'workflow',
    '/workflows/w1',
    {
      'GET /api/v1/workflows/w1': workflow,
      'GET /api/v1/workflows/w1/versions': [version],
      'GET /api/v1/workflows/w1/versions/1': version,
    },
    'Support',
  ],
]

// Colour contrast needs a real browser. The end-to-end tests check it there.
test.each(pages)('%s has no accessibility violations', async (_, path, routes, heading) => {
  const { container, unknown } = open(path, routes)
  await screen.findByRole('heading', { name: heading })
  const result = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } })
  expect(result.violations.map((item) => `${item.id}: ${item.nodes[0]?.html ?? ''}`)).toEqual([])
  expect(unknown).toEqual([])
})
