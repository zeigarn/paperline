import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { client, send } from '../../api/client'
import { useRecords } from '../../api/queries'
import { humanise } from '../../format'
import { Value } from '../../ui/Value'
import { Empty, ErrorNote, Loading, MoreButton, PageHead, Time } from '../../ui/kit'

export function RecordList() {
  const [search, setSearch] = useSearchParams()
  const collections = useQuery({
    queryKey: ['collections'],
    queryFn: () => send(client.GET('/api/v1/records/collections')),
  })
  const names = collections.data ?? []
  const chosen = names.find((name) => name === search.get('collection')) ?? names[0]

  return (
    <>
      <PageHead title="Records">What the workflows saved. Each record links to its run.</PageHead>
      {collections.isPending ? (
        <Loading what="records" />
      ) : collections.isError ? (
        <ErrorNote error={collections.error} retry={() => void collections.refetch()} />
      ) : chosen === undefined ? (
        <div className="sheet">
          <Empty title="There are no records yet">
            Add the step “Save record” to a workflow to collect its results here.
          </Empty>
        </div>
      ) : (
        <>
          <div role="group" aria-label="Collection" className="mb-3 flex flex-wrap gap-1.5">
            {names.map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={name === chosen}
                className="button aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-white"
                onClick={() => setSearch({ collection: name })}
              >
                {humanise(name)}
              </button>
            ))}
          </div>
          <RecordTable collection={chosen} />
        </>
      )}
    </>
  )
}

/** A table inside a table cell is hard to read, so a list of objects becomes one line for each. */
function Cell({ value }: { value: unknown }) {
  if (!Array.isArray(value) || !value.some((item) => typeof item === 'object'))
    return <Value value={value} />
  return (
    <ul className="min-w-48">
      {value.map((item: object | null, index) => (
        <li key={index}>
          {Object.values(item ?? {})
            .filter((part) => typeof part === 'string' || typeof part === 'number')
            .join(', ')}
        </li>
      ))}
    </ul>
  )
}

function RecordTable({ collection }: { collection: string }) {
  const records = useRecords(collection)
  if (records.isPending) return <Loading what="records" />
  if (records.isError) return <ErrorNote error={records.error} />
  const items = records.data.pages.flatMap((page) => page.items)
  // JSON in PostgreSQL has no order of its keys, so the columns are sorted once for all rows.
  const columns = [...new Set(items.flatMap((item) => Object.keys(item.data)))].sort()
  return (
    <>
      <div className="sheet overflow-x-auto" tabIndex={0} role="region" aria-label="Records">
        <table className="table table-rows">
          <thead>
            <tr>
              <th scope="col">Saved</th>
              {columns.map((column) => (
                <th key={column} scope="col">
                  {humanise(column)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                <td>
                  <Link to={`/runs/${item.run_id}`}>
                    <Time value={item.created_at} />
                  </Link>
                </td>
                {columns.map((column) => (
                  <td key={column} className="max-w-[34ch] min-w-32">
                    <Cell value={item.data[column]} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <MoreButton query={records} />
    </>
  )
}
