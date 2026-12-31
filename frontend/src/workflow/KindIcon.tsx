import { isAi, kindOf } from './nodeTypes'

/** Yellow is a model, which only proposes. A person has the full ink. */
function colorOf(type: string): string {
  if (isAi(type)) return 'bg-marker text-on-marker'
  if (type === 'approval') return 'bg-ink text-sheet'
  return 'bg-fill text-ink-soft'
}

export function KindIcon({ type, size = 32 }: { type: string; size?: number }) {
  const Icon = kindOf(type).icon
  return (
    <span
      aria-hidden
      style={{ width: size, height: size }}
      className={`grid shrink-0 place-items-center rounded-control ${colorOf(type)}`}
    >
      <Icon size={size * 0.54} strokeWidth={2} />
    </span>
  )
}
