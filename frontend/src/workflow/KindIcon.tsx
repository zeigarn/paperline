import { isAi, kindOf } from './nodeTypes'

/** The colour says who acts: yellow is a model, purple is a person, blue acts in other places. */
function colorOf(type: string): string {
  if (isAi(type)) return 'bg-marker text-on-marker'
  if (type === 'approval') return 'bg-person-pale text-person'
  if (type === 'record.save' || type === 'webhook.send') return 'bg-stamp-pale text-stamp'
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
