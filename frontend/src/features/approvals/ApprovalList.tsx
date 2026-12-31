import { Link, useSearchParams } from 'react-router'
import type { Schemas } from '../../api/client'
import { useApprovals } from '../../api/queries'
import { Status } from '../../ui/Status'
import { Choice, Empty, ErrorNote, Loading, MoreButton, PageHead, Time } from '../../ui/kit'
import { KindIcon } from '../../workflow/KindIcon'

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
      <div className="mb-5">
        <Choice
          label="Filter"
          value={state}
          options={[
            { value: 'pending', label: 'Open' },
            { value: 'closed', label: 'Closed' },
          ]}
          onChange={(item) => setSearch(item === 'closed' ? { state: 'closed' } : {})}
        />
      </div>
      {approvals.isPending ? (
        <Loading what="requests" />
      ) : approvals.isError ? (
        <ErrorNote error={approvals.error} retry={() => void approvals.refetch()} />
      ) : (
        <>
          {items.length === 0 ? (
            <Empty title={state === 'pending' ? 'No open requests' : 'No closed requests'}>
              {state === 'pending' &&
                'New requests appear here as soon as a workflow asks for one.'}
            </Empty>
          ) : (
            <ul className="-mx-3">
              {items.map((item) => (
                <Request key={item.id} item={item} />
              ))}
            </ul>
          )}
        </>
      )}
      <MoreButton query={approvals} />
    </>
  )
}

function Request({ item }: { item: Schemas['ApprovalOut'] }) {
  return (
    <li className="group relative px-3 hover:rounded-xl hover:bg-well">
      <div className="grid gap-x-6 gap-y-1 border-b border-rule py-4 group-last:border-0 sm:grid-cols-[1fr_auto] sm:items-center">
        <div className="flex gap-3.5">
          <KindIcon type="approval" size={36} />
          <div className="min-w-0">
            <Link
              to={`/approvals/${item.id}`}
              className="text-[1.0625rem] font-semibold text-ink after:absolute after:inset-0"
            >
              {item.step}
            </Link>
            <p className="text-ink-soft">
              {item.workflow.name}, started by {item.started_by.display_name}
            </p>
          </div>
        </div>
        <div className="max-sm:pl-12.5 sm:text-right">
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
      </div>
    </li>
  )
}
