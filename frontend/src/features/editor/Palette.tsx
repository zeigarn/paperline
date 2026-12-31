import { NODE_KINDS } from '../../workflow/nodeTypes'

/** The kind of data that a dragged step carries. */
export const STEP_TYPE = 'application/x-paperline-step'

const GROUPS: [string, string[]][] = [
  ['Start', ['trigger.manual', 'trigger.document']],
  ['Read', ['document.read', 'ai.extract', 'ai.classify']],
  ['Decide', ['validate', 'branch', 'approval']],
  ['Act', ['record.save', 'webhook.send']],
]

/** All step types. A click adds one after the selected step, dragging puts it anywhere. */
export function Palette({
  add,
  hasTrigger,
  details = false,
}: {
  add: (type: string) => void
  hasTrigger: boolean
  details?: boolean
}) {
  return (
    <div className="space-y-4">
      {GROUPS.map(([title, types]) => (
        <section key={title} aria-label={title}>
          <p className="mb-1 text-[0.93rem] font-medium text-ink-soft">{title}</p>
          <ul className="space-y-1">
            {types.map((type) => {
              const kind = NODE_KINDS[type]
              if (!kind) return null
              const Icon = kind.icon
              const blocked = hasTrigger && type.startsWith('trigger.')
              return (
                <li key={type}>
                  <button
                    type="button"
                    draggable={!blocked}
                    disabled={blocked}
                    title={blocked ? 'A workflow has exactly one start.' : kind.description}
                    onDragStart={(event) => {
                      event.dataTransfer.setData(STEP_TYPE, type)
                      event.dataTransfer.effectAllowed = 'copy'
                    }}
                    onClick={() => add(type)}
                    className="flex w-full cursor-pointer items-start gap-2.5 rounded border border-rule bg-sheet px-2.5 py-1.5 text-left font-medium hover:border-ink disabled:cursor-not-allowed disabled:border-transparent disabled:bg-transparent disabled:text-ink-soft"
                  >
                    <Icon size={17} className="mt-0.5 shrink-0" aria-hidden />
                    <span>
                      {kind.title}
                      {details && (
                        <span className="block font-normal text-ink-soft">
                          {blocked ? 'A workflow has exactly one start.' : kind.description}
                        </span>
                      )}
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </div>
  )
}
