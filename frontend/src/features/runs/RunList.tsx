import { Link, useSearchParams } from 'react-router'
import type { Schemas } from '../../api/client'
import { useRuns } from '../../api/queries'
import type { RunStatus } from '../../api/queries'
import { durationBetween } from '../../format'
import { Status, lookOf } from '../../ui/Status'
import { Empty, ErrorNote, Loading, MoreButton, PageHead, Time } from '../../ui/kit'

const FILTERS: RunStatus[] = ['running', 'waiting', 'succeeded', 'failed', 'cancelled']

export function RunList() {
  const [search, setSearch] = useSearchParams()
  const status = FILTERS.find((item) => item === search.get('status'))
  const runs = useRuns({ status })
  const items = runs.data?.pages.flatMap((page) => page.items) ?? []

  return (
    <>
      <PageHead title="Runs">Every start of a workflow, newest first.</PageHead>
      <div role="group" aria-label="Filter by status" className="mb-3 flex flex-wrap gap-1.5">
        {[undefined, ...FILTERS].map((item) => (
          <button
            key={item ?? 'all'}
            type="button"
            aria-pressed={item === status}
            onClick={() => setSearch(item ? { status: item } : {})}
            className="button aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-white"
          >
            {item ? lookOf(item).label : 'All'}
          </button>
        ))}
      </div>
      {runs.isPending ? (
        <Loading what="runs" />
      ) : runs.isError ? (
        <ErrorNote error={runs.error} retry={() => void runs.refetch()} />
      ) : (
        <div className="sheet">
          {items.length === 0 ? (
            <Empty title={status ? 'No run has this status' : 'Nothing has run yet'}>
              {status ? (
                'Choose another status to see more.'
              ) : (
                <>
                  Open a <Link to="/workflows">workflow</Link> and start it.
                </>
              )}
            </Empty>
          ) : (
            <RunTable runs={items} />
          )}
        </div>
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
    <div className="overflow-x-auto">
      <table className="table table-rows">
        <thead>
          <tr>
            <th scope="col">Started</th>
            {showWorkflow && (
              <th scope="col" className="max-sm:hidden">
                Workflow
              </th>
            )}
            <th scope="col" className="max-sm:hidden">
              Version
            </th>
            <th scope="col">Status</th>
            <th scope="col" className="max-sm:hidden">
              Started by
            </th>
            <th scope="col" className="max-sm:hidden">
              Time to finish
            </th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id}>
              <td>
                <Link to={`/runs/${run.id}`} className="font-medium">
                  <Time value={run.created_at} />
                </Link>
                {showWorkflow && <p className="sm:hidden">{run.workflow.name}</p>}
              </td>
              {showWorkflow && <td className="min-w-40 max-sm:hidden">{run.workflow.name}</td>}
              <td className="max-sm:hidden">{run.version_number}</td>
              <td className="sm:min-w-52">
                <Status status={run.status} />
                {run.error_message && (
                  <p className="mt-0.5 max-w-[46ch] text-[0.93rem] text-ink-soft">
                    {run.error_message}
                  </p>
                )}
              </td>
              <td className="whitespace-nowrap max-sm:hidden">{run.started_by.display_name}</td>
              <td className="whitespace-nowrap max-sm:hidden">
                {run.finished_at
                  ? durationBetween(run.created_at, run.finished_at)
                  : 'Not finished'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
