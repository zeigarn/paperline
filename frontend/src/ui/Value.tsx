import { TriangleAlert } from 'lucide-react'
import type { CSSProperties, ReactNode } from 'react'
import { humanise } from '../format'
import { t } from '../i18n'

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

/**
 * Shows any value of a step as text. Nothing from a document is ever rendered as markup. With
 * `turn`, a model proposed the value, and every part of it is marked.
 */
export function Value({ value, turn }: { value: unknown; turn?: number }) {
  if (value === null || value === undefined || value === '')
    return <span className="text-ink-soft italic">{t('No value')}</span>
  if (Array.isArray(value)) return <List items={value} turn={turn} />
  if (isObject(value)) return <Values values={value} proposed={() => turn !== undefined} />
  const text =
    typeof value === 'boolean' ? (
      <>{value ? t('Yes') : t('No')}</>
    ) : (
      <span className="whitespace-pre-wrap wrap-anywhere">
        {typeof value === 'string' ? value : JSON.stringify(value)}
      </span>
    )
  return turn === undefined ? text : <Marked turn={turn}>{text}</Marked>
}

function List({ items, turn }: { items: unknown[]; turn: number | undefined }) {
  if (items.length === 0) return <span className="text-ink-soft italic">{t('None')}</span>
  if (!items.every(isObject))
    return (
      <ul className="list-disc pl-5">
        {items.map((item, index) => (
          <li key={index}>
            <Value value={item} turn={turn} />
          </li>
        ))}
      </ul>
    )
  const columns = [...new Set(items.flatMap((item) => Object.keys(item)))]
  return (
    <div className="overflow-x-auto">
      <table className="table text-small">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {humanise(column)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item, index) => (
            <tr key={index}>
              {columns.map((column) => (
                <td key={column}>
                  <Value value={item[column]} turn={turn} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** The highlighter: a model proposed this and nobody has confirmed it. `turn` draws one by one. */
export function Marked({ children, turn }: { children: ReactNode; turn?: number }) {
  return (
    <mark
      className={`marker ${turn === undefined ? '' : 'marker-drawn'}`}
      style={turn === undefined ? undefined : ({ '--turn': turn } as CSSProperties)}
    >
      {children}
    </mark>
  )
}

/** Names and values. `proposed` marks values that only a model has seen so far. */
export function Values({
  values,
  labels = {},
  proposed,
  wrong,
  note,
  dense = false,
}: {
  values: Record<string, unknown>
  labels?: Record<string, string>
  proposed?: (key: string) => boolean
  /** What a rule has found to be wrong. */
  wrong?: (key: string) => boolean
  /** Something to know about the value. */
  note?: (key: string) => string | undefined
  /** Many values that are read at once. */
  dense?: boolean
}) {
  const entries = Object.entries(values)
  if (entries.length === 0) return <p className="text-ink-soft">{t('This step has no result.')}</p>
  return (
    <dl className="grid grid-cols-1 sm:grid-cols-[minmax(8rem,11rem)_1fr]">
      {entries.map(([key, value], index) => (
        <div key={key} data-value={key} className="group contents">
          <dt className={`pr-4 text-ink-soft ${dense ? 'pt-1.5 sm:pb-1' : 'pt-2.5 sm:pb-2.5'}`}>
            {labels[key] ?? humanise(key)}
          </dt>
          <dd
            className={`min-w-0 font-document text-[1.0625rem] leading-snug tabular-nums ${dense ? 'pb-1.5 sm:pt-1.5 sm:pb-1' : 'pb-2.5 sm:pt-2.5'}`}
          >
            {wrong?.(key) ? (
              <span className="flex gap-2 font-semibold text-bad">
                <TriangleAlert size={18} className="mt-0.5 shrink-0" aria-label={t('Not passed')} />
                <Value value={value} />
              </span>
            ) : (
              <Value value={value} turn={proposed?.(key) ? index : undefined} />
            )}
            {note?.(key) && (
              <span className="block font-sans text-small text-ink-soft">{note(key)}</span>
            )}
          </dd>
        </div>
      ))}
    </dl>
  )
}
