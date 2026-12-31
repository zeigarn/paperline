import { Link } from 'react-router'
import type { Schemas } from '../../api/client'
import { RUN_LABELS, Status } from '../../ui/Status'
import { Time } from '../../ui/kit'

/** Runs whose document has the same bytes. They say nothing about other files with the same content. */
export function EarlierRuns({
  runs,
  one,
  many,
}: {
  runs: Schemas['RunWithDocument'][]
  one: string
  many: string
}) {
  return (
    <>
      <p className="font-medium">{runs.length === 1 ? one : many}</p>
      <ul className="mt-1 space-y-1">
        {runs.map((run) => (
          <li key={run.run_id}>
            <p className="flex flex-wrap items-center gap-x-4">
              <Link to={`/runs/${run.run_id}`}>
                {run.workflow}, <Time value={run.created_at} />
              </Link>
              <Status status={run.status} label={RUN_LABELS[run.status]} />
            </p>
          </li>
        ))}
      </ul>
    </>
  )
}
