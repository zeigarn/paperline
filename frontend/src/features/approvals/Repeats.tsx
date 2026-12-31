import { TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { Schemas } from '../../api/client'
import { count, joinWords } from '../../format'
import { rich, t } from '../../i18n'
import { Notice, Time } from '../../ui/kit'

type Approval = Schemas['ApprovalDetail']
type Similar = Schemas['SimilarRequest']

/** The names of the values that identify the case, for example "Supplier and Invoice number". */
const caseOf = ({ fields, unique_by }: Approval) =>
  joinWords(
    fields.filter((field) => unique_by.includes(field.key)).map((field) => `“${field.label}”`),
  )

/** The earlier requests that nobody may approve again without having looked at them. */
export const toConfirm = (approval: Approval) =>
  approval.status === 'pending' ? approval.similar.filter((item) => item.needs_confirmation) : []

/** A run with two approvals happened once, and not twice. */
export const runsOf = (items: Similar[]) => new Set(items.map((item) => item.run_id)).size

/** Stands above everything else, because it can mean that something is paid twice. */
export function EarlierApprovals({ approval }: { approval: Approval }) {
  const items = toConfirm(approval)
  if (items.length === 0) return null
  const times = runsOf(items)
  return (
    <section aria-labelledby="earlier" className="mb-7 xl:mb-5">
      <Notice tone="bad">
        <h2 id="earlier" className="flex items-start gap-2.5 text-[1.1875rem]">
          <TriangleAlert size={20} className="mt-1 shrink-0 text-bad" aria-hidden />
          {times === 1
            ? t('This was already approved once')
            : t('This was already approved {times}', { times: count(times, 'time') })}
        </h2>
        <List items={items} approval={approval} />
        <p className="mt-2">
          {t('Approve it again only if it really has to happen a second time.')}
        </p>
      </Notice>
    </section>
  )
}

/** Requests that need no confirmation, and why a comparison was not possible. */
export function OtherRequests({ approval }: { approval: Approval }) {
  const loud = toConfirm(approval)
  const items = approval.similar.filter((item) => !loud.includes(item))
  const incomplete = approval.status === 'pending' && approval.compared === false
  if (items.length === 0 && !incomplete) return null
  return (
    <div>
      <h3>{t('Other requests for the same case')}</h3>
      <List items={items} approval={approval} />
      {incomplete && (
        <p className="mt-1">
          {approval.unique_by.length === 1
            ? t('{case} has to be known to find them, and a value is missing.', {
                case: caseOf(approval),
              })
            : t('{case} have to be known to find them, and a value is missing.', {
                case: caseOf(approval),
              })}{' '}
          {approval.document
            ? t('Only requests with exactly the same file were searched.')
            : t('Nothing was compared.')}
        </p>
      )}
    </div>
  )
}

function List({ items, approval }: { items: Similar[]; approval: Approval }) {
  return (
    <ul className="mt-1.5 space-y-1.5">
      {items.map((item) => (
        <li key={item.approval_id}>
          <p>
            {sameness(item, approval)} {decision(item)} {effectOf(item)}{' '}
            <Link to={`/runs/${item.run_id}`}>{t('See this run')}</Link>
          </p>
        </li>
      ))}
    </ul>
  )
}

function sameness(item: Similar, approval: Approval): string {
  if (item.same_document && item.same_values)
    return t('Same file and same {case}:', { case: caseOf(approval) })
  return item.same_document
    ? t('Same file:')
    : t('Another file with the same {case}:', { case: caseOf(approval) })
}

function decision(item: Similar): ReactNode {
  const time = <Time value={item.decided_at ?? item.created_at} />
  if (item.status === 'pending') return rich('waiting for a decision since {time}.', { time })
  const name = item.decided_by?.display_name ?? t('somebody')
  return item.status === 'approved'
    ? rich('approved by {name}, {time}.', { name, time })
    : rich('rejected by {name}, {time}.', { name, time })
}

function effectOf({ status, effects, needs_confirmation: active }: Similar): string {
  if (status !== 'approved') return ''
  const words = []
  if (effects.includes('saved')) words.push(t('were saved'))
  if (effects.includes('sent')) words.push(t('were sent'))
  if (effects.includes('may_be_sent')) words.push(t('may have been sent'))
  if (words.length > 0) return t('Its values {effects}.', { effects: joinWords(words) })
  return active
    ? t('Its run has not saved or sent them so far.')
    : t('Its run ended without any effect.')
}
