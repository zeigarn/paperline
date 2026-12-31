import {
  Ban,
  Check,
  CircleDashed,
  CornerDownRight,
  Hourglass,
  LoaderCircle,
  UserRoundPen,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

interface Look {
  label: string
  icon: LucideIcon
  color: string
  turning?: boolean
}

/** One look for each state. The text always says the same as the colour and the icon. */
const LOOKS: Record<string, Look> = {
  pending: { label: 'Not started', icon: CircleDashed, color: 'text-ink-soft' },
  queued: { label: 'Waiting for a worker', icon: Hourglass, color: 'text-stamp' },
  running: { label: 'Running', icon: LoaderCircle, color: 'text-stamp', turning: true },
  waiting: { label: 'Waiting for approval', icon: UserRoundPen, color: 'text-person' },
  succeeded: { label: 'Succeeded', icon: Check, color: 'text-good' },
  failed: { label: 'Failed', icon: X, color: 'text-bad' },
  skipped: { label: 'Skipped', icon: CornerDownRight, color: 'text-ink-soft' },
  cancelled: { label: 'Cancelled', icon: Ban, color: 'text-ink-soft' },
  lease_expired: { label: 'Worker lost', icon: X, color: 'text-bad' },
  approved: { label: 'Approved', icon: Check, color: 'text-good' },
  rejected: { label: 'Rejected', icon: X, color: 'text-bad' },
}

const UNKNOWN: Look = { label: 'Unknown', icon: CircleDashed, color: 'text-ink-soft' }

export const lookOf = (status: string) => LOOKS[status] ?? UNKNOWN

export function StatusIcon({ status, size = 17 }: { status: string; size?: number }) {
  const { icon: Icon, color, turning } = lookOf(status)
  return (
    <Icon
      size={size}
      strokeWidth={2.4}
      aria-hidden
      className={`shrink-0 ${color} ${turning ? 'turning' : ''}`}
    />
  )
}

export function Status({ status, label }: { status: string; label?: string }) {
  const look = lookOf(status)
  return (
    <span
      className={`inline-flex items-center gap-1.5 font-medium whitespace-nowrap ${look.color}`}
    >
      <StatusIcon status={status} />
      {label ?? look.label}
    </span>
  )
}
