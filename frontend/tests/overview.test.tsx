import { screen, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import { ticksFor } from '../src/features/overview/DailyChart'
import { open, signedIn } from './app'
import type { Routes } from './app'
import { approval, overview, run, stepNumbers, workflow } from './data'

const routes: Routes = {
  'GET /api/v1/metrics/overview': overview(),
  'GET /api/v1/metrics/steps': [stepNumbers],
  'GET /api/v1/workflows': [workflow],
}

const figure = (name: string) => screen.getByText(name, { selector: 'dt' }).parentElement

test('the overview shows what was measured and says so if there is nothing', async () => {
  open('/', { ...routes, 'GET /api/v1/runs': { items: [run()], next_cursor: null } })
  expect(
    await screen.findByRole('heading', { level: 1, name: '2 runs wait for a person' }),
  ).toBeVisible()
  expect(await screen.findByText('Runs started')).toBeVisible()
  expect(figure('Runs started')).toHaveTextContent('1815 succeeded')
  expect(figure('Failed')).toHaveTextContent('1See failed runs')
  expect(figure('Processing time, median')).toHaveTextContent('2.1 s95 of 100 need less than 9.4 s')
  expect(figure('Wait for a person, median')).toHaveTextContent('None yet')
  const step = (await screen.findByText('Find the topic')).closest('tr')
  expect(step).toHaveTextContent('ai timeout')
})

test('an approver first sees the own work', async () => {
  open('/', {
    ...routes,
    'GET /api/v1/auth/me': signedIn('approver'),
    'GET /api/v1/approvals': {
      items: [approval(), approval({ id: 'a2', can_decide: false })],
      next_cursor: null,
    },
  })
  expect(await screen.findByRole('heading', { name: '1 decision waits for you' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Open the oldest request' })).toHaveAttribute(
    'href',
    '/approvals/a1',
  )
})

test('the filter is sent to the server together with the time zone', async () => {
  const queries: string[] = []
  const { user } = open('/', {
    ...routes,
    'GET /api/v1/metrics/overview': (_, request) => {
      const query = new URL(request.url).searchParams
      queries.push(`${query.get('days')} ${query.get('workflow_id') ?? 'all'}`)
      expect(query.get('time_zone')).toBeTruthy()
      return overview()
    },
  })
  await user.click(await screen.findByRole('button', { name: '7 days' }))
  await screen.findByRole('option', { name: 'Support' })
  await user.selectOptions(screen.getByLabelText('Workflow'), 'Support')
  await expect.poll(() => queries).toEqual(['30 all', '7 all', '7 w1'])
})

test('the chart can be read with the keyboard and as a table', async () => {
  const { user } = open('/', routes)
  const chart = await screen.findByRole('group', { name: /Runs per day/ })
  chart.focus()
  await user.keyboard('{ArrowLeft}')
  expect(chart).toHaveTextContent('Tue, 1 Dec: 3 succeeded, 2 not finished')
  await user.keyboard('{ArrowLeft}')
  expect(chart).toHaveTextContent('Mon, 30 Nov: 12 succeeded, 1 failed')
  await user.keyboard('{ArrowLeft}{ArrowLeft}')
  expect(chart).toHaveTextContent('Sun, 29 Nov: no runs')

  await user.click(screen.getByRole('button', { name: 'Table' }))
  const table = screen.getByRole('region', { name: 'Runs per day as a table' })
  // The day without runs is left out.
  expect(within(table).getAllByRole('row')).toHaveLength(3)
  expect(within(table).getByRole('row', { name: '30 Nov 12 0 0 1' })).toBeVisible()
})

test('the lines of the chart have round numbers', () => {
  expect(ticksFor(0)).toEqual([0, 1])
  expect(ticksFor(3)).toEqual([0, 1, 2, 3])
  expect(ticksFor(13)).toEqual([0, 5, 10, 15])
  expect(ticksFor(800)).toEqual([0, 200, 400, 600, 800])
})
