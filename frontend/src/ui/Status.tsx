import { ArrowDown, Check, LoaderCircle, Minus, UserRound, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

interface Look {
  label: string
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
  approved: { label: 'Approved', icon: Check, color: DONE },
  rejected: { label: 'Rejected', icon: X, color: PROBLEM },
}

const UNKNOWN: Look = { label: 'Unknown', color: EMPTY }

export const lookOf = (status: string) => LOOKS[status] ?? UNKNOWN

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
