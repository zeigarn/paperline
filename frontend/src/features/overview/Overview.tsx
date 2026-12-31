import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { Schemas } from '../../api/client'
import {
  useApprovals,
  useCan,
  useOverview,
  useRuns,
  useStepNumbers,
  useWorkflows,
} from '../../api/queries'
import type { Period } from '../../api/queries'
import { count, formatDuration } from '../../format'
import { Button, Choice, Empty, ErrorNote, Loading, PageHead, Paper } from '../../ui/kit'
import { RunTable } from '../runs/RunList'
import { DailyChart, DailyTable } from './DailyChart'

const PERIODS = ['7', '30', '90'] as const

export function Overview() {
  const [search, setSearch] = useSearchParams()
  const days = PERIODS.find((item) => item === search.get('days')) ?? '30'
  const workflow = search.get('workflow') ?? ''
  const period: Period = { days: Number(days), workflow_id: workflow || undefined }
  const overview = useOverview(period)
  const workflows = useWorkflows()
  const set = (name: string, value: string) =>
    setSearch((current) => {
      const next = new URLSearchParams(current)
      next.set(name, value)
      if (!value) next.delete(name)
      return next
    })

  return (
    <>
      <Headline now={overview.data?.now} />
      <div className="mb-9 flex flex-wrap items-center gap-x-8 gap-y-3">
        <Choice
          label="Period"
          value={days}
          options={PERIODS.map((item) => ({ value: item, label: `${item} days` }))}
          onChange={(value) => set('days', value)}
        />
        <select
          aria-label="Workflow"
          className="input w-auto max-w-full"
          value={workflow}
          onChange={(event) => set('workflow', event.target.value)}
        >
          <option value="">All workflows</option>
          {workflows.data?.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </div>
      {overview.isPending ? (
        <Loading what="the numbers" />
      ) : overview.isError ? (
        <ErrorNote error={overview.error} retry={() => void overview.refetch()} />
      ) : (
        <div
          className={`space-y-10 transition-opacity ${overview.isPlaceholderData ? 'opacity-50' : ''}`}
        >
          <Numbers overview={overview.data} days={Number(days)} />
          <Steps period={period} />
          <Latest workflow={workflow || undefined} />
        </div>
      )}
    </>
  )
}

/** The first thing to know: is somebody waiting for me, or for anybody? */
function Headline({ now }: { now: Schemas['Now'] | undefined }) {
  const approver = useCan('approval:decide')
  const pending = useApprovals('pending', approver)
  const mine = pending.data?.pages[0]?.items.filter((item) => item.can_decide) ?? []
  const first = mine[0]
  const more = pending.data?.pages[0]?.next_cursor ? 'More than ' : ''
  const title = first
    ? `${more}${count(mine.length, 'decision')} ${mine.length === 1 ? 'waits' : 'wait'} for you`
    : now === undefined || (approver && pending.isPending)
      ? 'Overview'
      : now.waiting > 0
        ? `${count(now.waiting, 'run')} ${now.waiting === 1 ? 'waits' : 'wait'} for a person`
        : now.running > 0
          ? `${count(now.running, 'run')} ${now.running === 1 ? 'is' : 'are'} in progress`
          : 'Nothing is waiting'
  return (
    <PageHead
      title={title}
      name="Overview"
      actions={
        first && (
          <Link to={`/approvals/${first.id}`} className="button button-primary">
            Open the oldest request
          </Link>
        )
      }
    >
      {now && now.running > 0 && now.waiting > 0 && (
        <p>{count(now.running, 'run')} in progress at this moment.</p>
      )}
    </PageHead>
  )
}

function Numbers({ overview, days }: { overview: Schemas['Overview']; days: number }) {
  const [view, setView] = useState<'chart' | 'table'>('chart')
  const sum = (key: 'succeeded' | 'failed' | 'cancelled' | 'open') =>
    overview.days.reduce((total, day) => total + day[key], 0)
  const total = sum('succeeded') + sum('failed') + sum('cancelled') + sum('open')
  const { processing, waiting, decisions } = overview
  const decided = decisions.approved + decisions.rejected

  if (total === 0)
    return (
      <Empty title={`No run was started in the last ${days} days`}>
        Open a <Link to="/workflows">workflow</Link> and start it. Its numbers appear here.
      </Empty>
    )
  return (
    <>
      <dl className="grid grid-cols-2 gap-x-5 gap-y-7 sm:gap-x-8 xl:grid-cols-4">
        <Figure name="Runs started" value={total.toLocaleString('en-GB')}>
          {sum('succeeded').toLocaleString('en-GB')} finished
        </Figure>
        <Figure name="Failed" value={sum('failed').toLocaleString('en-GB')}>
          {sum('failed') > 0 ? (
            <Link to="/runs?status=failed">See failed runs</Link>
          ) : (
            'No problem in this period'
          )}
        </Figure>
        <Figure name="Processing time, median" value={duration(processing.median_seconds)}>
          {slowest(processing) ?? 'No run has finished yet'}
        </Figure>
        <Figure name="Wait for a person, median" value={duration(waiting.median_seconds)}>
          {decided > 0
            ? `${decisions.approved} approved, ${decisions.rejected} rejected`
            : 'Nothing was decided yet'}
        </Figure>
      </dl>
      <section aria-labelledby="daily" className="paper px-4 py-4 sm:px-7 sm:py-6">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 id="daily">Runs per day</h2>
          <Choice
            label="Show runs per day as"
            value={view}
            options={[
              { value: 'chart', label: 'Chart' },
              { value: 'table', label: 'Table' },
            ]}
            onChange={setView}
          />
        </div>
        {view === 'chart' ? (
          <DailyChart days={overview.days} />
        ) : (
          <DailyTable days={overview.days} />
        )}
      </section>
    </>
  )
}

const duration = (seconds: number | null) =>
  seconds === null ? 'None yet' : formatDuration(seconds * 1000)

const slowest = ({ p95_seconds }: Schemas['Durations']) =>
  p95_seconds === null ? null : `95 of 100 need less than ${formatDuration(p95_seconds * 1000)}`

function Figure({ name, value, children }: { name: string; value: string; children: ReactNode }) {
  return (
    <div className="flex flex-col ">
      <dt className="text-ink-soft">{name}</dt>
      <dd className="text-[2rem] leading-tight whitespace-nowrap tracking-[-0.024em] sm:text-[3rem]">
        {value}
      </dd>
      <dd className="mt-1 text-small text-ink-soft">{children}</dd>
    </div>
  )
}

/** "NO_TEXT_LAYER" becomes "no text layer". */
const readable = (code: string) => code.toLowerCase().replaceAll('_', ' ')

/** Enough to see where the trouble is. */
const SHOWN = 5

function Steps({ period }: { period: Period }) {
  const steps = useStepNumbers(period)
  const [all, setAll] = useState(false)
  if (steps.isError) return <ErrorNote error={steps.error} />
  if (!steps.data || steps.data.length === 0) return null
  return (
    <section aria-labelledby="steps" className="paper px-4 py-4 sm:px-7 sm:py-6">
      <h2 id="steps">Steps</h2>
      <p className="mb-3 text-ink-soft">Those that failed most often come first.</p>
      <div
        className="-mx-3 overflow-x-auto"
        tabIndex={0}
        role="region"
        aria-label="Numbers of each step"
      >
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Step</th>
              <th scope="col" className="number">
                Finished
              </th>
              <th scope="col" className="number">
                Failed
              </th>
              <th scope="col" className="number max-sm:hidden">
                Tried again
              </th>
              <th scope="col" className="number">
                Median time
              </th>
              <th scope="col" className="number max-sm:hidden">
                95 of 100 below
              </th>
            </tr>
          </thead>
          <tbody>
            {steps.data.slice(0, all ? undefined : SHOWN).map((step) => (
              <tr key={`${step.workflow_id}-${step.node_id}`}>
                <td>
                  <span className="font-medium">{step.name}</span>
                  <span className="block text-small text-ink-soft">{step.workflow_name}</span>
                </td>
                <td className="number">{step.finished}</td>
                <td className="number">
                  <span className={step.failed > 0 ? 'font-semibold text-bad' : ''}>
                    {step.failed}
                  </span>
                  {step.most_common_error && (
                    <span className="block text-small text-ink-soft">
                      {readable(step.most_common_error)}
                    </span>
                  )}
                </td>
                <td className="number max-sm:hidden">{step.retried}</td>
                <td className="number whitespace-nowrap">
                  {duration(step.durations.median_seconds)}
                </td>
                <td className="number whitespace-nowrap max-sm:hidden">
                  {duration(step.durations.p95_seconds)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!all && steps.data.length > SHOWN && (
        <Button tone="quiet" className="mt-2 -ml-2.5" onClick={() => setAll(true)}>
          Show all {steps.data.length} steps
        </Button>
      )}
    </section>
  )
}

function Latest({ workflow }: { workflow: string | undefined }) {
  const runs = useRuns({ workflow_id: workflow })
  const items = runs.data?.pages[0]?.items.slice(0, 5) ?? []
  if (items.length === 0) return null
  return (
    <section aria-labelledby="latest">
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h2 id="latest">Latest runs</h2>
        <Link to="/runs">See all runs</Link>
      </div>
      <Paper>
        <RunTable runs={items} />
      </Paper>
    </section>
  )
}
