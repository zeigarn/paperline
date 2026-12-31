import { ArrowDown, Check, LoaderCircle, Minus, UserRound, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { t, word } from '../i18n'
import type { Text } from '../i18n'

interface Look {
  label: Text
  icon?: LucideIcon
  color: string
  turning?: boolean
}

const EMPTY = 'border-2 border-rule-strong text-ink-soft'
const QUIET = 'bg-fill-deep text-ink-soft'
const DONE = 'bg-stamp text-on-stamp'
const PROBLEM = 'bg-bad text-sheet'

/** One look for each state. The text next to it always says the same. */
const LOOKS: Record<string, Look> = {
  pending: { label: 'Not started', color: EMPTY },
  queued: { label: 'Waiting for a worker', color: 'border-2 border-stamp' },
  running: { label: 'Running', icon: LoaderCircle, color: 'text-stamp', turning: true },
  waiting: { label: 'Waiting for approval', icon: UserRound, color: 'bg-person text-sheet' },
  succeeded: { label: 'Succeeded', icon: Check, color: DONE },
  failed: { label: 'Failed', icon: X, color: PROBLEM },
  skipped: { label: 'Skipped', icon: ArrowDown, color: QUIET },
  cancelled: { label: 'Cancelled', icon: Minus, color: QUIET },
  lease_expired: { label: 'Worker lost', icon: X, color: PROBLEM },
  unmet: { label: 'Did not pass', icon: X, color: PROBLEM },
  unreached: { label: 'Not reached', color: EMPTY },
  approved: { label: 'Approved', icon: Check, color: DONE },
  rejected: { label: 'Rejected', icon: X, color: PROBLEM },
}

const UNKNOWN: Look = { label: 'Unknown', color: EMPTY }

export function lookOf(status: string): Omit<Look, 'label'> & { label: string } {
  const look = LOOKS[status] ?? UNKNOWN
  return { ...look, label: word(look.label) }
}

/**
 * What a step means for a person. For the engine a step has succeeded when it did its work, also if
 * its work was to find a wrong amount or to record a "no".
 */
export function outcomeOf(step: {
  status: string
  type: string
  started_at: string | null
  taken_port: string | null
  output: Record<string, unknown> | null
}): string {
  if (step.status === 'cancelled' && !step.started_at) return 'unreached'
  if (step.status !== 'succeeded') return step.status
  if (step.type === 'approval') return step.taken_port === 'rejected' ? 'rejected' : 'approved'
  return step.output?.passed === false ? 'unmet' : 'succeeded'
}

/** A run that has ended without an error. It may have ended with a "no". */
export const runLabel = (status: string) => (status === 'succeeded' ? t('Finished') : undefined)

export function StatusIcon({ status, size = 18 }: { status: string; size?: number }) {
  const { icon: Icon, color, turning } = lookOf(status)
  return (
    <span
      aria-hidden
      style={{ width: size, height: size }}
      className={`inline-grid shrink-0 place-items-center rounded-full ${color}`}
    >
      {Icon && (
        <Icon
          size={turning ? size : size * 0.66}
          strokeWidth={turning ? 2.6 : 3.4}
          className={turning ? 'turning' : ''}
        />
      )}
    </span>
  )
}

export function Status({ status, label }: { status: string; label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 font-medium whitespace-nowrap">
      <StatusIcon status={status} />
      {label ?? lookOf(status).label}
    </span>
  )
}
