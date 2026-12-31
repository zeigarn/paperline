import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { Schemas } from '../../api/client'
import { useAuditEvents } from '../../api/queries'
import { formatClock, formatLongDay, humanise } from '../../format'
import { Choice, Empty, ErrorNote, Loading, MoreButton } from '../../ui/kit'
import { ROLES } from './roles'

type Event = Schemas['AuditOut']

/** The beginning of the action, as the server filters it. */
const AREAS = [
  { value: '', label: 'Everything' },
  { value: 'approval.', label: 'Decisions' },
  { value: 'run.', label: 'Runs' },
  { value: 'workflow.', label: 'Workflows' },
  { value: 'user.', label: 'People' },
  { value: 'destination.', label: 'Destinations' },
]

export function Activity() {
  const [area, setArea] = useState('')
  const events = useAuditEvents(area)
  const items = events.data?.pages.flatMap((page) => page.items) ?? []
  const days = Map.groupBy(items, (event) => formatLongDay(event.at))
  return (
    <>
      <h2>Activity</h2>
      <p className="mt-1 mb-5 text-ink-soft">
        Who did what. Entries are written together with the action and can never be changed.
      </p>
      <div className="mb-6">
        <Choice label="Show" value={area} options={AREAS} onChange={setArea} />
      </div>
      {events.isPending ? (
        <Loading what="the activity" />
      ) : events.isError ? (
        <ErrorNote error={events.error} retry={() => void events.refetch()} />
      ) : items.length === 0 ? (
        <Empty title="Nothing of this kind has happened yet" />
      ) : (
        <div className="space-y-8">
          {[...days].map(([day, list]) => (
            <section key={day} aria-label={day}>
              <h3 className="mb-1">{day}</h3>
              <ol className="border-t border-rule">
                {list.map((event) => (
                  <li
                    key={event.id}
                    className="grid grid-cols-[4.5rem_minmax(0,1fr)] border-b border-rule py-2.5"
                  >
                    <time dateTime={event.at} className="text-ink-soft tabular-nums">
                      {formatClock(event.at)}
                    </time>
                    <p className="wrap-anywhere">
                      <span className="font-medium">
                        {event.actor?.display_name ?? 'The installation'}
                      </span>{' '}
                      <Sentence event={event} />
                    </p>
                  </li>
                ))}
              </ol>
            </section>
          ))}
        </div>
      )}
      <MoreButton query={events} />
    </>
  )
}

const text = (value: unknown) => (typeof value === 'string' ? value : '')

function changesOf(details: Record<string, unknown>): string {
  const parts = Object.entries(details).map(([key, value]) => {
    if (key === 'roles' && Array.isArray(value))
      return `roles: ${value.map((role) => ROLES[String(role)]?.label ?? String(role)).join(', ')}`
    if (key === 'is_active') return value ? 'switched on' : 'switched off'
    if (key === 'archived') return value ? 'archived' : 'restored'
    if (key === 'password') return 'new password'
    if (key === 'description') return 'new description'
    return `${humanise(key).toLowerCase()}: ${String(value)}`
  })
  return parts.length > 0 ? ` (${parts.join(', ')})` : ''
}

/** One sentence for each action. An unknown one is shown as it is, never hidden. */
function Sentence({ event }: { event: Event }): ReactNode {
  const { details } = event
  const name = event.target_name ?? 'something that no longer exists'
  const target =
    event.run_id !== null ? (
      <Link to={`/runs/${event.run_id}`}>{name}</Link>
    ) : event.target_type === 'workflow' && event.target_id ? (
      <Link to={`/workflows/${event.target_id}`}>{name}</Link>
    ) : (
      name
    )
  switch (event.action) {
    case 'user.signed_in':
      return 'signed in'
    case 'user.signed_out':
      return 'signed out'
    case 'user.password_changed':
      return 'changed the own password'
    case 'user.created':
      return `added ${name}${changesOf(details)}`
    case 'user.updated':
      return `changed ${name}${changesOf(details)}`
    case 'approval.approved':
      return <>approved values of {target}</>
    case 'approval.rejected':
      return <>rejected values of {target}</>
    case 'run.started':
      return <>started {target}</>
    case 'run.cancelled':
      return <>cancelled a run of {target}</>
    case 'document.uploaded':
      return `uploaded ${name}`
    case 'draft.saved':
      return <>saved the draft of {target}</>
    case 'workflow.created':
      return <>created {target}</>
    case 'workflow.updated':
      return (
        <>
          changed {target}
          {changesOf(details)}
        </>
      )
    case 'workflow.published':
      return (
        <>
          published version {String(details.version)} of {target}
        </>
      )
    case 'destination.created':
      return `added the destination ${name}${details.origin ? ` (${text(details.origin)})` : ''}`
    case 'destination.updated':
      return `changed the destination ${name}${changesOf(details)}`
    case 'destination.tested':
      return `sent a test to ${name}`
    default:
      return `${event.action} ${name}`
  }
}
