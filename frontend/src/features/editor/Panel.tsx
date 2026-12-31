import { Trash2, TriangleAlert, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Schemas } from '../../api/client'
import {
  canConnect,
  connect,
  disconnect,
  linkId,
  removeSteps,
  updateStep,
} from '../../workflow/edit'
import type { Draft } from '../../workflow/edit'
import { t } from '../../i18n'
import { fromServer } from '../../i18n/server'
import { KindIcon } from '../../workflow/KindIcon'
import { isTrigger, kindOf, portLabel, portsOf } from '../../workflow/nodeTypes'
import type { GraphNode } from '../../workflow/nodeTypes'
import { Button } from '../../ui/kit'
import { IconButton, TextInput } from './inputs'
import { Settings } from './Settings'

type Issue = Schemas['Issue']

interface Props {
  graph: Draft
  node: GraphNode
  issues: Issue[]
  defaults: Schemas['NodeTypeOut'] | undefined
  change: (graph: Draft, name?: string) => void
  close: () => void
}

/** A message of the server without the name of the step, which is already the title. */
const plain = (issue: Issue, node: GraphNode) =>
  fromServer(issue.message.replace(`“${node.name}”: `, ''))

/** On a small screen the settings are below the list, so choosing a step has to lead there. */
function useArrival() {
  const ref = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (window.matchMedia('(min-width: 64rem)').matches) return
    ref.current?.scrollIntoView({ block: 'start' })
    ref.current?.focus({ preventScroll: true })
  }, [])
  return ref
}

/** Where the problem is, without the parts that only name the variant of a rule or of a value. */
const placeOf = ({ path }: Issue) =>
  path
    .filter((_, index) => !(path[0] === 'rules' && index === 2))
    .filter((part, index) => index === 0 || !['ref', 'fixed', '$ref'].includes(String(part)))
    .join('.')

export function StepPanel({ graph, node, issues, defaults, change, close }: Props) {
  const heading = useArrival()
  const own = issues.filter((issue) => issue.node_ids.includes(node.id))
  const errorAt = (...path: (string | number)[]) => {
    const issue = own.find((item) => item.path.length > 0 && placeOf(item) === path.join('.'))
    return issue && plain(issue, node)
  }
  const general = own.filter((issue) => issue.path.length === 0)

  return (
    <section aria-label={t('Settings of {name}', { name: node.name })}>
      <div className="flex items-start gap-3 px-5 pt-4 pb-1">
        <KindIcon type={node.type} size={38} />
        <div className="min-w-0 flex-1">
          <h2 ref={heading} tabIndex={-1} className="outline-none wrap-anywhere">
            {node.name}
          </h2>
          <p className="text-small text-ink-soft">{kindOf(node.type).description}</p>
        </div>
        <IconButton label={t('Close the settings')} onClick={close}>
          <X size={18} aria-hidden />
        </IconButton>
      </div>
      <div className="space-y-6 px-5 py-4">
        {general.length > 0 && (
          <ul className="space-y-2">
            {general.map((issue, index) => (
              <li key={index}>
                <IssueLine issue={issue} text={plain(issue, node)} />
              </li>
            ))}
          </ul>
        )}
        <TextInput
          label={t('Name of the step')}
          maxLength={80}
          value={node.name}
          error={node.name.trim() ? undefined : t('This must not be empty.')}
          onChange={(name) => change(updateStep(graph, node.id, { name }), `${node.id}.name`)}
        />
        <Settings graph={graph} node={node} change={change} errorAt={errorAt} />
        <Connections graph={graph} node={node} change={change} />
        {defaults && !isTrigger(node.type) && node.type !== 'approval' && (
          <Limits graph={graph} node={node} defaults={defaults} change={change} />
        )}
        <Button tone="danger" onClick={() => change(removeSteps(graph, [node.id]))}>
          <Trash2 size={16} aria-hidden />
          {t('Remove this step')}
        </Button>
      </div>
    </section>
  )
}

export function IssueLine({ issue, text }: { issue: Issue; text: string }) {
  return (
    <span className="flex gap-2">
      <TriangleAlert
        size={17}
        className={`mt-0.5 shrink-0 ${issue.severity === 'error' ? 'text-bad' : 'text-ink-soft'}`}
        aria-label={issue.severity === 'error' ? t('Problem') : t('Note')}
      />
      <span>{text}</span>
    </span>
  )
}

/** The same as drawing a line in the picture, for the keyboard and for small screens. */
function Connections({ graph, node, change }: Pick<Props, 'graph' | 'node' | 'change'>) {
  const names = new Map(graph.nodes.map((item) => [item.id, item.name]))
  return (
    <fieldset>
      <legend className="mb-1.5 font-semibold">{t('What comes next')}</legend>
      <div className="space-y-3">
        {portsOf(node).map((port) => {
          const label = portLabel(node, port)
          const links = graph.edges.filter((link) => link.source === node.id && link.port === port)
          const targets = graph.nodes.filter((item) => canConnect(graph, node.id, port, item.id))
          return (
            <div key={port}>
              <p className="text-ink-soft">{label}</p>
              <ul>
                {links.map((link) => (
                  <li key={link.target} className="flex items-center justify-between gap-2">
                    <span className="font-medium">{names.get(link.target) ?? link.target}</span>
                    <IconButton
                      label={t('Disconnect {output} from {step}', {
                        output: label,
                        step: names.get(link.target) ?? link.target,
                      })}
                      onClick={() => change(disconnect(graph, [linkId(link)]))}
                    >
                      <X size={16} aria-hidden />
                    </IconButton>
                  </li>
                ))}
              </ul>
              {targets.length > 0 && (
                <select
                  aria-label={t('Connect {output} to', { output: label })}
                  className="input mt-1"
                  value=""
                  onChange={(event) => change(connect(graph, node.id, port, event.target.value))}
                >
                  <option value="">
                    {links.length > 0 ? t('Also continue with') : t('The path ends here')}
                  </option>
                  {targets.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              )}
            </div>
          )
        })}
      </div>
    </fieldset>
  )
}

function Limits({
  graph,
  node,
  defaults,
  change,
}: Pick<Props, 'graph' | 'node' | 'change'> & { defaults: Schemas['NodeTypeOut'] }) {
  const number = (
    key: 'timeout_seconds' | 'max_attempts',
    label: string,
    usual: number,
    most: number,
  ) => (
    <NumberInput
      label={label}
      hint={t('Usually {usual}. At most {most}.', { usual, most })}
      most={most}
      value={node[key] ?? null}
      onChange={(value) =>
        change(updateStep(graph, node.id, { [key]: value }), `${node.id}.${key}`)
      }
    />
  )
  return (
    <details>
      <summary className="font-semibold">{t('Time limit and attempts')}</summary>
      <div className="mt-3 space-y-4">
        {number('timeout_seconds', t('Seconds for one attempt'), defaults.timeout_seconds, 1800)}
        {number('max_attempts', t('Attempts'), defaults.max_attempts, 10)}
        <p className="text-ink-soft">
          {t(
            'Only problems that can pass, such as a busy model, are tried again. If a worker disappears, every step is started up to three times.',
          )}
        </p>
      </div>
    </details>
  )
}

function NumberInput({
  value,
  most,
  onChange,
  ...rest
}: {
  label: string
  hint: string
  value: number | null
  most: number
  onChange: (value: number | null) => void
}) {
  const [text, setText] = useState(value === null ? '' : String(value))
  const number = Number(text)
  const fits = text === '' || (/^\d+$/.test(text) && number >= 1 && number <= most)
  return (
    <TextInput
      {...rest}
      optional
      value={text}
      error={fits ? undefined : t('Enter a whole number from 1 to {most}.', { most })}
      onChange={(next) => {
        setText(next)
        if (next === '') onChange(null)
        else if (/^\d+$/.test(next) && Number(next) >= 1 && Number(next) <= most)
          onChange(Number(next))
      }}
    />
  )
}
