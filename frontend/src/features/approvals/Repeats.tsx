import { TriangleAlert } from 'lucide-react'
import { Link } from 'react-router'
import type { Schemas } from '../../api/client'
import { count } from '../../format'
import { Notice, Time } from '../../ui/kit'

type Approval = Schemas['ApprovalDetail']
type Similar = Schemas['SimilarRequest']

const inWords = (words: string[]) =>
  words.length < 2 ? (words[0] ?? '') : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`

/** The names of the values that identify the case, for example "Supplier and Invoice number". */
const caseOf = ({ fields, unique_by }: Approval) =>
  inWords(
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
            ? 'This was already approved once'
            : `This was already approved ${count(times, 'time')}`}
        </h2>
        <List items={items} approval={approval} />
        <p className="mt-2">Approve it again only if it really has to happen a second time.</p>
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
      <h3>Other requests for the same case</h3>
      <List items={items} approval={approval} />
      {incomplete && (
        <p className="mt-1">
          {caseOf(approval)} {approval.unique_by.length === 1 ? 'has' : 'have'} to be known to find
          them, and a value is missing.{' '}
          {approval.document
            ? 'Only requests with exactly the same file were searched.'
            : 'Nothing was compared.'}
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
            {sameness(item, approval)} {decision(item)}{' '}
            <Time value={item.decided_at ?? item.created_at} />. {effectOf(item)}{' '}
            <Link to={`/runs/${item.run_id}`}>See this run</Link>
          </p>
        </li>
      ))}
    </ul>
  )
}

function sameness(item: Similar, approval: Approval): string {
  if (item.same_document && item.same_values) return `Same file and same ${caseOf(approval)}:`
  return item.same_document ? 'Same file:' : `Another file with the same ${caseOf(approval)}:`
}

function decision({ status, decided_by: person }: Similar): string {
  if (status === 'pending') return 'waiting for a decision since'
  return `${status} by ${person?.display_name ?? 'somebody'},`
}

function effectOf({ status, effects, needs_confirmation: active }: Similar): string {
  if (status !== 'approved') return ''
  const words = []
  if (effects.includes('saved')) words.push('were saved')
  if (effects.includes('sent')) words.push('were sent')
  if (effects.includes('may_be_sent')) words.push('may have been sent')
  if (words.length > 0) return `Its values ${inWords(words)}.`
  return active ? 'Its run has not saved or sent them so far.' : 'Its run ended without any effect.'
}
