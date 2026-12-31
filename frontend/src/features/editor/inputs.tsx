/** Inputs of the settings forms. Each one is a labelled field that reports its new value. */
import { ArrowDown, ArrowUp, ChevronRight, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { t, word } from '../../i18n'
import type { Text } from '../../i18n'
import { isRef, outputsOf, slug, stepsBefore } from '../../workflow/edit'
import type { Draft } from '../../workflow/edit'
import type { Ref, ScalarValue } from '../../workflow/config'
import { Button, Field } from '../../ui/kit'

interface Common {
  label: string
  hint?: ReactNode
  error?: string
}

export function TextInput({
  value,
  onChange,
  lines,
  optional,
  maxLength,
  placeholder,
  ...common
}: Common & {
  value: string
  onChange: (value: string) => void
  lines?: number
  optional?: boolean
  maxLength?: number
  placeholder?: string
}) {
  return (
    <Field {...common} optional={optional}>
      {(props) => {
        const all = {
          ...props,
          value,
          maxLength,
          placeholder,
          className: 'input',
          onChange: (event: { target: { value: string } }) => onChange(event.target.value),
        }
        return lines ? <textarea {...all} rows={lines} /> : <input {...all} />
      }}
    </Field>
  )
}

/**
 * A name that other steps use, for example `net_amount`. It is taken over when the field is left,
 * so that half a word never becomes a name.
 */
export function NameInput({
  value,
  taken,
  onChange,
  ...common
}: Common & { value: string; taken: string[]; onChange: (value: string) => void }) {
  const [text, setText] = useState<string | null>(null)
  const commit = () => {
    if (text !== null && text !== value) onChange(slug(text, taken))
    setText(null)
  }
  return (
    <Field {...common}>
      {(props) => (
        <input
          {...props}
          className="input"
          maxLength={40}
          value={text ?? value}
          onChange={(event) => setText(event.target.value)}
          onBlur={commit}
          onKeyDown={(event) => {
            if (event.key === 'Enter') commit()
          }}
        />
      )}
    </Field>
  )
}

export function SelectInput<Option extends string>({
  value,
  options,
  onChange,
  ...common
}: Common & {
  value: Option
  options: Record<Option, string>
  onChange: (value: Option) => void
}) {
  return (
    <Field {...common}>
      {(props) => (
        <select
          {...props}
          className="input"
          value={value}
          onChange={(event) => onChange(event.target.value as Option)}
        >
          {Object.entries<string>(options).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      )}
    </Field>
  )
}

export function CheckInput({
  label,
  checked,
  onChange,
}: {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
}) {
  return (
    <label className="flex items-start gap-2.5">
      <input
        type="checkbox"
        className="mt-0.5 size-4.5 shrink-0"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      {label}
    </label>
  )
}

interface Where {
  graph: Draft
  step: string
}

const FIXED = '#fixed'

/** The values of earlier steps, grouped by step. */
function Sources({ graph, step, current }: Where & { current: string }) {
  const groups = stepsBefore(graph, step).map((node) => ({
    node,
    outputs: outputsOf(node).map((output) => ({
      ...output,
      ref: `nodes.${node.id}.output.${output.path}`,
    })),
  }))
  const isKnown =
    current === '' || groups.some((group) => group.outputs.some((item) => item.ref === current))
  return (
    <>
      <option value="">{t('Choose a value')}</option>
      {!isKnown && (
        <option value={current}>{t('Not available here: {name}', { name: current })}</option>
      )}
      {groups
        .filter((group) => group.outputs.length > 0)
        .map(({ node, outputs }) => (
          <optgroup key={node.id} label={node.name}>
            {outputs.map((output) => (
              <option key={output.ref} value={output.ref}>
                {output.label}
              </option>
            ))}
          </optgroup>
        ))}
    </>
  )
}

/** Chooses a value of an earlier step. */
export function RefInput({
  graph,
  step,
  value,
  onChange,
  ...common
}: Common & Where & { value: Ref | undefined; onChange: (value: Ref) => void }) {
  const current = value?.$ref ?? ''
  return (
    <Field {...common}>
      {(props) => (
        <select
          {...props}
          className="input"
          value={current}
          onChange={(event) => onChange({ $ref: event.target.value })}
        >
          <Sources graph={graph} step={step} current={current} />
        </select>
      )}
    </Field>
  )
}

/** Chooses a value of an earlier step, or takes a fixed text. */
export function ValueInput({
  graph,
  step,
  value,
  onChange,
  ...common
}: Common &
  Where & { value: Ref | ScalarValue | undefined; onChange: (value: Ref | string) => void }) {
  const fixed = value !== undefined && !isRef(value)
  const current = isRef(value) ? value.$ref : ''
  return (
    <div className="space-y-2">
      <Field {...common}>
        {(props) => (
          <select
            {...props}
            className="input"
            value={fixed ? FIXED : current}
            onChange={(event) =>
              onChange(event.target.value === FIXED ? '' : { $ref: event.target.value })
            }
          >
            <Sources graph={graph} step={step} current={current} />
            <option value={FIXED}>{t('Fixed text')}</option>
          </select>
        )}
      </Field>
      {fixed && (
        <input
          aria-label={t('Fixed text for {name}', { name: common.label })}
          className="input"
          value={String(value ?? '')}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </div>
  )
}

/**
 * A list of small forms with buttons to add, remove and move them. Only one form is open at a time,
 * so that a list of many stays short.
 */
export function ListInput<Item>({
  title,
  one,
  items,
  summary,
  create,
  onChange,
  children,
  most = 30,
  error,
}: {
  title: string
  /** What one item is called, for example "field". */
  one: Text
  items: Item[]
  summary: (item: Item) => string
  create: () => Item
  onChange: (items: Item[], removed?: Item) => void
  children: (item: Item, change: (item: Item) => void, index: number) => ReactNode
  most?: number
  error?: string
}) {
  const [open, setOpen] = useState(items.length === 1 ? 0 : -1)
  const move = (from: number, to: number) => {
    const next = [...items]
    next.splice(to, 0, ...next.splice(from, 1))
    onChange(next)
    setOpen(to)
  }
  return (
    <fieldset>
      <legend className="mb-1.5 font-semibold">{title}</legend>
      {error && <p className="mb-2 font-medium text-bad">{error}</p>}
      <ol className="space-y-1.5">
        {items.map((item, index) => {
          const name = `${word(one)} ${index + 1}`
          return (
            <li key={index} className="rounded-control bg-well">
              <div className="flex items-start gap-1 px-1.5 py-1">
                <button
                  type="button"
                  aria-expanded={index === open}
                  onClick={() => setOpen(index === open ? -1 : index)}
                  className="flex min-w-0 flex-1 cursor-pointer items-start gap-1.5 rounded-control px-1 py-1.5 text-left font-medium hover:text-stamp"
                >
                  <ChevronRight
                    size={16}
                    className={`mt-0.5 shrink-0 transition-[rotate] ${index === open ? 'rotate-90' : ''}`}
                    aria-hidden
                  />
                  <span className="min-w-0 wrap-anywhere">{summary(item) || name}</span>
                </button>
                <span className="flex shrink-0">
                  <IconButton
                    label={t('Move {name} up', { name })}
                    disabled={index === 0}
                    onClick={() => move(index, index - 1)}
                  >
                    <ArrowUp size={16} aria-hidden />
                  </IconButton>
                  <IconButton
                    label={t('Move {name} down', { name })}
                    disabled={index === items.length - 1}
                    onClick={() => move(index, index + 1)}
                  >
                    <ArrowDown size={16} aria-hidden />
                  </IconButton>
                  <IconButton
                    label={t('Remove {name}', { name })}
                    onClick={() => {
                      onChange(
                        items.filter((_, other) => other !== index),
                        item,
                      )
                      setOpen(-1)
                    }}
                  >
                    <Trash2 size={16} aria-hidden />
                  </IconButton>
                </span>
              </div>
              {index === open && (
                <div className="space-y-3 px-3 pt-1 pb-4">
                  {children(item, (next) => onChange(items.with(index, next)), index)}
                </div>
              )}
            </li>
          )
        })}
      </ol>
      <Button
        className="mt-2.5"
        disabled={items.length >= most}
        onClick={() => {
          onChange([...items, create()])
          setOpen(items.length)
        }}
      >
        <Plus size={16} aria-hidden />
        {t('Add {name}', { name: word(one) })}
      </Button>
    </fieldset>
  )
}

export function IconButton({
  label,
  children,
  ...rest
}: {
  label: string
  children: ReactNode
  disabled?: boolean
  onClick: () => void
}) {
  return (
    <button type="button" aria-label={label} title={label} className="icon-button" {...rest}>
      {children}
    </button>
  )
}
