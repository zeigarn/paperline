import { KindIcon } from '../../workflow/KindIcon'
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
          <p className="mb-0.5 px-2 text-small text-ink-soft">{title}</p>
          <ul>
            {types.map((type) => {
              const kind = NODE_KINDS[type]
              if (!kind) return null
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
                    className={`flex w-full cursor-pointer gap-2.5 rounded-control px-2 py-1.5 text-left font-medium hover:bg-well disabled:cursor-not-allowed disabled:text-ink-soft disabled:hover:bg-transparent ${details ? 'items-start' : 'items-center'}`}
                  >
                    <KindIcon type={type} size={details ? 34 : 28} />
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
