import { Link, useSearchParams } from 'react-router'
import type { Schemas } from '../../api/client'
import { useRuns } from '../../api/queries'
import type { RunStatus } from '../../api/queries'
import { durationBetween } from '../../format'
import { rich, t } from '../../i18n'
import { fromServer } from '../../i18n/server'
import { Status, lookOf, runLabel } from '../../ui/Status'
import { Choice, Empty, ErrorNote, Loading, MoreButton, PageHead, Paper, Time } from '../../ui/kit'

const FILTERS: RunStatus[] = ['running', 'waiting', 'succeeded', 'failed', 'cancelled']

export function RunList() {
  const [search, setSearch] = useSearchParams()
  const status = FILTERS.find((item) => item === search.get('status'))
  const runs = useRuns({ status })
  const items = runs.data?.pages.flatMap((page) => page.items) ?? []

  return (
    <>
      <PageHead title={t('Runs')}>{t('Every start of a workflow, newest first.')}</PageHead>
      <div className="mb-5">
        <Choice
          label={t('Filter by status')}
          value={status ?? 'all'}
          options={[
            { value: 'all', label: t('All') },
            ...FILTERS.map((item) => ({
              value: item,
              label: runLabel(item) ?? lookOf(item).label,
            })),
          ]}
          onChange={(item) => setSearch(item === 'all' ? {} : { status: item })}
        />
      </div>
      {runs.isPending ? (
        <Loading what="runs" />
      ) : runs.isError ? (
        <ErrorNote error={runs.error} retry={() => void runs.refetch()} />
      ) : (
        <>
          {items.length === 0 ? (
            <Empty title={status ? t('No run has this status') : t('Nothing has run yet')}>
              {status
                ? t('Choose another status to see more.')
                : rich('Open a {workflow} and start it.', {
                    workflow: <Link to="/workflows">{t('workflow')}</Link>,
                  })}
            </Empty>
          ) : (
            <Paper>
              <RunTable runs={items} />
            </Paper>
          )}
        </>
      )}
      <MoreButton query={runs} />
    </>
  )
}

export function RunTable({
  runs,
  showWorkflow = true,
}: {
  runs: Schemas['RunOut'][]
  showWorkflow?: boolean
}) {
  return (
    <div className="-mx-3 overflow-x-auto">
      <table className="table table-rows">
        <thead>
          <tr>
            <th scope="col">{showWorkflow ? t('Workflow') : t('Started')}</th>
            <th scope="col">{t('Status')}</th>
            <th scope="col" className="max-md:hidden">
              {t('Started by')}
            </th>
            {showWorkflow && (
              <th scope="col" className="max-md:hidden">
                {t('Started')}
              </th>
            )}
            <th scope="col" className="number max-md:hidden">
              {t('Time to finish')}
            </th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id} className="relative">
              <td>
                {/* The link covers the whole row, so every part of it can be pressed. */}
                <Link
                  to={`/runs/${run.id}`}
                  className="font-medium text-ink after:absolute after:inset-0"
                >
                  {showWorkflow ? run.workflow.name : <Time value={run.created_at} />}
                </Link>
                <p className="text-small text-ink-soft">
                  {t('Version {number}', { number: run.version_number })}
                  {showWorkflow && (
                    <span className="md:hidden">
                      , <Time value={run.created_at} />
                    </span>
                  )}
                </p>
              </td>
              <td className="md:min-w-52">
                <Status status={run.status} label={runLabel(run.status)} />
                {run.error_message && (
                  <p className="mt-1 max-w-[52ch] text-small text-ink-soft max-md:line-clamp-2">
                    {fromServer(run.error_message)}
                  </p>
                )}
              </td>
              <td className="whitespace-nowrap max-md:hidden">{run.started_by.display_name}</td>
              {showWorkflow && (
                <td className="max-md:hidden">
                  <Time value={run.created_at} />
                </td>
              )}
              <td className="number whitespace-nowrap max-md:hidden">
                {run.finished_at
                  ? durationBetween(run.created_at, run.finished_at)
                  : t('Not finished')}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
