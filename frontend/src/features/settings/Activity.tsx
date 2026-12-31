import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { Schemas } from '../../api/client'
import { useAuditEvents } from '../../api/queries'
import { formatClock, formatLongDay, humanise } from '../../format'
import { lower, rich, t } from '../../i18n'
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
] as const

export function Activity() {
  const [area, setArea] = useState<(typeof AREAS)[number]['value']>('')
  const events = useAuditEvents(area)
  const items = events.data?.pages.flatMap((page) => page.items) ?? []
  const days = Map.groupBy(items, (event) => formatLongDay(event.at))
  return (
    <>
      <h2>{t('Activity')}</h2>
      <p className="mt-1 mb-5 text-ink-soft">
        {t('Who did what. Entries are written together with the action and can never be changed.')}
      </p>
      <div className="mb-6">
        <Choice
          label={t('Show')}
          value={area}
          options={AREAS.map(({ value, label }) => ({ value, label: t(label) }))}
          onChange={setArea}
        />
      </div>
      {events.isPending ? (
        <Loading what="the activity" />
      ) : events.isError ? (
        <ErrorNote error={events.error} retry={() => void events.refetch()} />
      ) : items.length === 0 ? (
        <Empty title={t('Nothing of this kind has happened yet')} />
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
                        {event.actor?.display_name ?? t('The installation')}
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
      return t('roles: {roles}', {
        roles: value.map((role) => ROLES[String(role)]?.label ?? String(role)).join(', '),
      })
    if (key === 'is_active') return value ? t('switched on') : t('switched off')
    if (key === 'archived') return value ? t('archived') : t('restored')
    if (key === 'password') return t('new password')
    if (key === 'description') return t('new description')
    return `${lower(humanise(key))}: ${String(value)}`
  })
  return parts.length > 0 ? ` (${parts.join(', ')})` : ''
}

/** One sentence for each action. An unknown one is shown as it is, never hidden. */
function Sentence({ event }: { event: Event }): ReactNode {
  const { details } = event
  const name = event.target_name ?? t('something that no longer exists')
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
      return t('signed in')
    case 'user.signed_out':
      return t('signed out')
    case 'user.password_changed':
      return t('changed the own password')
    case 'user.created':
      return t('added {name}', { name: name + changesOf(details) })
    case 'user.updated':
      return t('changed {name}', { name: name + changesOf(details) })
    case 'approval.approved':
      return rich('approved values of {target}', { target })
    case 'approval.rejected':
      return rich('rejected values of {target}', { target })
    case 'run.started':
      return rich('started {target}', { target })
    case 'run.cancelled':
      return rich('cancelled a run of {target}', { target })
    case 'document.uploaded':
      return t('uploaded {name}', { name })
    case 'draft.saved':
      return rich('saved the draft of {target}', { target })
    case 'workflow.created':
      return rich('created {target}', { target })
    case 'workflow.updated':
      return (
        <>
          {rich('changed {name}', { name: target })}
          {changesOf(details)}
        </>
      )
    case 'workflow.published':
      return rich('published version {version} of {target}', {
        version: String(details.version),
        target,
      })
    case 'destination.created':
      return t('added the destination {name}', {
        name: details.origin ? `${name} (${text(details.origin)})` : name,
      })
    case 'destination.updated':
      return t('changed the destination {name}', { name: name + changesOf(details) })
    case 'destination.tested':
      return t('sent a test to {name}', { name })
    default:
      return `${event.action} ${name}`
  }
}
