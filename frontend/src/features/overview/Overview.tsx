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
import { count, formatDuration, formatNumber } from '../../format'
import { rich, t } from '../../i18n'
import { fromServer } from '../../i18n/server'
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
          label={t('Period')}
          value={days}
          options={PERIODS.map((item) => ({
            value: item,
            label: t('{count} days', { count: item }),
          }))}
          onChange={(value) => set('days', value)}
        />
        <select
          aria-label={t('Workflow')}
          className="input w-auto max-w-full"
          value={workflow}
          onChange={(event) => set('workflow', event.target.value)}
        >
          <option value="">{t('All workflows')}</option>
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
  const decisions = count(mine.length, 'decision')
  const more = pending.data?.pages[0]?.next_cursor
  const title = first
    ? t(mine.length === 1 ? '{count} waits for you' : '{count} wait for you', {
        count: more ? t('More than {count}', { count: decisions }) : decisions,
      })
    : now === undefined || (approver && pending.isPending)
      ? t('Overview')
      : now.waiting > 0
        ? t(now.waiting === 1 ? '{count} waits for a person' : '{count} wait for a person', {
            count: count(now.waiting, 'run'),
          })
        : now.running > 0
          ? t(now.running === 1 ? '{count} is in progress' : '{count} are in progress', {
              count: count(now.running, 'run'),
            })
          : t('Nothing is waiting')
  return (
    <PageHead
      title={title}
      name={t('Overview')}
      actions={
        first && (
          <Link to={`/approvals/${first.id}`} className="button button-primary">
            {t('Open the oldest request')}
          </Link>
        )
      }
    >
      {now && now.running > 0 && now.waiting > 0 && (
        <p>{t('{count} in progress at this moment.', { count: count(now.running, 'run') })}</p>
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
      <Empty title={t('No run was started in the last {days} days', { days })}>
        {rich('Open a {workflow} and start it. Its numbers appear here.', {
          workflow: <Link to="/workflows">{t('workflow')}</Link>,
        })}
      </Empty>
    )
  return (
    <>
      <dl className="grid grid-cols-2 gap-x-5 gap-y-7 sm:gap-x-8 xl:grid-cols-4">
        <Figure name={t('Runs started')} value={formatNumber(total)}>
          {t('{count} finished', { count: formatNumber(sum('succeeded')) })}
        </Figure>
        <Figure name={t('Failed')} value={formatNumber(sum('failed'))}>
          {sum('failed') > 0 ? (
            <Link to="/runs?status=failed">{t('See failed runs')}</Link>
          ) : (
            t('No problem in this period')
          )}
        </Figure>
        <Figure name={t('Processing time, median')} value={duration(processing.median_seconds)}>
          {slowest(processing) ?? t('No run has finished yet')}
        </Figure>
        <Figure name={t('Wait for a person, median')} value={duration(waiting.median_seconds)}>
          {decided > 0
            ? t('{approved} approved, {rejected} rejected', decisions)
            : t('Nothing was decided yet')}
        </Figure>
      </dl>
      <section aria-labelledby="daily" className="paper px-4 py-4 sm:px-7 sm:py-6">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 id="daily">{t('Runs per day')}</h2>
          <Choice
            label={t('Show runs per day as')}
            value={view}
            options={[
              { value: 'chart', label: t('Chart') },
              { value: 'table', label: t('Table') },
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
  seconds === null ? t('None yet') : formatDuration(seconds * 1000)

const slowest = ({ p95_seconds }: Schemas['Durations']) =>
  p95_seconds === null
    ? null
    : t('95 of 100 need less than {time}', { time: formatDuration(p95_seconds * 1000) })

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
const readable = (code: string) => fromServer(code.toLowerCase().replaceAll('_', ' '))

/** Enough to see where the trouble is. */
const SHOWN = 5

function Steps({ period }: { period: Period }) {
  const steps = useStepNumbers(period)
  const [all, setAll] = useState(false)
  if (steps.isError) return <ErrorNote error={steps.error} />
  if (!steps.data || steps.data.length === 0) return null
  return (
    <section aria-labelledby="steps" className="paper px-4 py-4 sm:px-7 sm:py-6">
      <h2 id="steps">{t('Steps')}</h2>
      <p className="mb-3 text-ink-soft">{t('Those that failed most often come first.')}</p>
      <div
        className="-mx-3 overflow-x-auto"
        tabIndex={0}
        role="region"
        aria-label={t('Numbers of each step')}
      >
        <table className="table">
          <thead>
            <tr>
              <th scope="col">{t('Step')}</th>
              <th scope="col" className="number">
                {t('Finished')}
              </th>
              <th scope="col" className="number">
                {t('Failed')}
              </th>
              <th scope="col" className="number max-sm:hidden">
                {t('Tried again')}
              </th>
              <th scope="col" className="number">
                {t('Median time')}
              </th>
              <th scope="col" className="number max-sm:hidden">
                {t('95 of 100 below')}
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
          {t('Show all {count} steps', { count: steps.data.length })}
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
        <h2 id="latest">{t('Latest runs')}</h2>
        <Link to="/runs">{t('See all runs')}</Link>
      </div>
      <Paper>
        <RunTable runs={items} />
      </Paper>
    </section>
  )
}
