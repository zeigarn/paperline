import { Link, useSearchParams } from 'react-router'
import type { Schemas } from '../../api/client'
import { useApprovals } from '../../api/queries'
import { t } from '../../i18n'
import { Status } from '../../ui/Status'
import { Choice, Empty, ErrorNote, Loading, MoreButton, PageHead, Time } from '../../ui/kit'

export function ApprovalList() {
  const [search, setSearch] = useSearchParams()
  const state = search.get('state') === 'closed' ? 'closed' : 'pending'
  const approvals = useApprovals(state)
  const items = approvals.data?.pages.flatMap((page) => page.items) ?? []

  return (
    <>
      <PageHead title={t('Approvals')}>
        {state === 'pending'
          ? t('Workflows that wait for a decision. The oldest request comes first.')
          : t('What was decided, by whom and when.')}
      </PageHead>
      <div className="mb-5">
        <Choice
          label={t('Filter')}
          value={state}
          options={[
            { value: 'pending', label: t('Open') },
            { value: 'closed', label: t('Closed') },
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
            <Empty title={state === 'pending' ? t('No open requests') : t('No closed requests')}>
              {state === 'pending' &&
                t('New requests appear here as soon as a workflow asks for one.')}
            </Empty>
          ) : (
            <ul className="max-w-4xl space-y-3">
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
    <li className="paper relative px-4 py-4 transition-[translate] duration-200 ease-settle hover:translate-x-1.5 sm:px-6">
      <div className="grid gap-x-6 gap-y-1 sm:grid-cols-[1fr_auto] sm:items-center">
        <div className="min-w-0">
          <Link
            to={`/approvals/${item.id}`}
            className="text-[1.375rem] leading-tight tracking-[-0.01em] text-ink after:absolute after:inset-0"
          >
            {item.step}
          </Link>
          <p className="text-ink-soft">
            {t('{workflow}, started by {name}', {
              workflow: item.workflow.name,
              name: item.started_by.display_name,
            })}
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
                  ? t(item.status === 'approved' ? 'Approved by {name}' : 'Rejected by {name}', {
                      name: item.decided_by.display_name,
                    })
                  : undefined
              }
            />
          ) : (
            !item.can_decide && <p className="text-ink-soft">{t('You started this run')}</p>
          )}
        </div>
      </div>
    </li>
  )
}
