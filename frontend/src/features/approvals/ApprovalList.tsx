import { Link, useSearchParams } from 'react-router'
import type { Schemas } from '../../api/client'
import { useApprovals } from '../../api/queries'
import { Status } from '../../ui/Status'
import { Empty, ErrorNote, Loading, MoreButton, PageHead, Time } from '../../ui/kit'

export function ApprovalList() {
  const [search, setSearch] = useSearchParams()
  const state = search.get('state') === 'closed' ? 'closed' : 'pending'
  const approvals = useApprovals(state)
  const items = approvals.data?.pages.flatMap((page) => page.items) ?? []

  return (
    <>
      <PageHead title="Approvals">
        Workflows that wait for a decision. The oldest request comes first.
      </PageHead>
      <div role="group" aria-label="Filter" className="mb-3 flex gap-1.5">
        {(['pending', 'closed'] as const).map((item) => (
          <button
            key={item}
            type="button"
            aria-pressed={item === state}
            className="button aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-white"
            onClick={() => setSearch(item === 'closed' ? { state: 'closed' } : {})}
          >
            {item === 'pending' ? 'Open' : 'Closed'}
          </button>
        ))}
      </div>
      {approvals.isPending ? (
        <Loading what="requests" />
      ) : approvals.isError ? (
        <ErrorNote error={approvals.error} retry={() => void approvals.refetch()} />
      ) : (
        <div className="sheet">
          {items.length === 0 ? (
            <Empty title={state === 'pending' ? 'No open requests' : 'No closed requests'}>
              {state === 'pending' &&
                'New requests appear here as soon as a workflow asks for one.'}
            </Empty>
          ) : (
            <ul className="divide-y divide-rule">
              {items.map((item) => (
                <Request key={item.id} item={item} />
              ))}
            </ul>
          )}
        </div>
      )}
      <MoreButton query={approvals} />
    </>
  )
}

function Request({ item }: { item: Schemas['ApprovalOut'] }) {
  return (
    <li className="relative grid gap-x-6 gap-y-1 px-5 py-4 hover:bg-[#f6f9f6] sm:grid-cols-[1fr_auto] sm:items-center">
      <div>
        <Link to={`/approvals/${item.id}`} className="font-semibold after:absolute after:inset-0">
          {item.step}
        </Link>
        <p className="text-ink-soft">
          {item.workflow.name}, started by {item.started_by.display_name}
        </p>
      </div>
      <div className="sm:text-right">
        <p className="text-ink-soft">
          <Time value={item.decided_at ?? item.created_at} />
        </p>
        {item.status !== 'pending' ? (
          <Status
            status={item.status}
            label={
              item.decided_by
                ? `${item.status === 'approved' ? 'Approved' : 'Rejected'} by ${item.decided_by.display_name}`
                : undefined
            }
          />
        ) : (
          !item.can_decide && <p className="text-ink-soft">You started this run</p>
        )}
      </div>
    </li>
  )
}
