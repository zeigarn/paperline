import type { CSSProperties, ReactNode } from 'react'
import { humanise } from '../format'

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

/** Shows any value of a step as text. Nothing from a document is ever rendered as markup. */
export function Value({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === '')
    return <span className="text-ink-soft italic">No value</span>
  if (typeof value === 'boolean') return <>{value ? 'Yes' : 'No'}</>
  if (Array.isArray(value)) return <List items={value} />
  if (isObject(value)) return <Values values={value} />
  return (
    <span className="whitespace-pre-wrap wrap-anywhere">
      {typeof value === 'string' ? value : JSON.stringify(value)}
    </span>
  )
}

function List({ items }: { items: unknown[] }) {
  if (items.length === 0) return <span className="text-ink-soft italic">None</span>
  if (!items.every(isObject))
    return (
      <ul className="list-disc pl-5">
        {items.map((item, index) => (
          <li key={index}>
            <Value value={item} />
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
                  <Value value={item[column]} />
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
}: {
  values: Record<string, unknown>
  labels?: Record<string, string>
  proposed?: (key: string) => boolean
}) {
  const entries = Object.entries(values)
  if (entries.length === 0) return <p className="text-ink-soft">This step has no result.</p>
  return (
    <dl className="grid grid-cols-1 sm:grid-cols-[minmax(8rem,13rem)_1fr]">
      {entries.map(([key, value], index) => (
        <div key={key} className="group contents">
          <dt className="pt-3 pr-4 text-ink-soft sm:border-b sm:border-rule sm:pb-3 sm:group-last:border-0">
            {labels[key] ?? humanise(key)}
          </dt>
          <dd className="min-w-0 border-b border-rule pb-3 font-medium group-last:border-0 sm:pt-3">
            {proposed?.(key) && value !== null && !isObject(value) && !Array.isArray(value) ? (
              <Marked turn={index}>
                <Value value={value} />
              </Marked>
            ) : (
              <Value value={value} />
            )}
          </dd>
        </div>
      ))}
    </dl>
  )
}
