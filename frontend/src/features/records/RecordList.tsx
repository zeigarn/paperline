import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { client, send } from '../../api/client'
import { useRecords } from '../../api/queries'
import { humanise } from '../../format'
import { t } from '../../i18n'
import { Value } from '../../ui/Value'
import { Choice, Empty, ErrorNote, Loading, MoreButton, PageHead, Paper, Time } from '../../ui/kit'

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
      <PageHead title={t('Records')}>
        {t('What the workflows saved. Each record links to its run.')}
      </PageHead>
      {collections.isPending ? (
        <Loading what="records" />
      ) : collections.isError ? (
        <ErrorNote error={collections.error} retry={() => void collections.refetch()} />
      ) : chosen === undefined ? (
        <Empty title={t('There are no records yet')}>
          {t('Add the step “Save record” to a workflow to collect its results here.')}
        </Empty>
      ) : (
        <>
          <div className="mb-5">
            <Choice
              label={t('Collection')}
              value={chosen}
              options={names.map((name) => ({ value: name, label: humanise(name) }))}
              onChange={(name) => setSearch({ collection: name })}
            />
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

const isName = (key: string) => /title|name|supplier|subject|topic/.test(key)

function RecordTable({ collection }: { collection: string }) {
  const records = useRecords(collection)
  if (records.isPending) return <Loading what="records" />
  if (records.isError) return <ErrorNote error={records.error} />
  const items = records.data.pages.flatMap((page) => page.items)
  // JSON in PostgreSQL has no order of its keys, so the columns are sorted once for all rows. What
  // names a record comes first, because the last columns may be outside of the screen.
  const columns = [...new Set(items.flatMap((item) => Object.keys(item.data)))].sort(
    (a, b) => Number(isName(b)) - Number(isName(a)) || a.localeCompare(b),
  )
  return (
    <>
      <Paper>
        <div className="-mx-3 overflow-x-auto" tabIndex={0} role="region" aria-label={t('Records')}>
          <table className="table table-rows">
            <thead>
              <tr>
                <th scope="col">{t('Saved')}</th>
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
      </Paper>
      <MoreButton query={records} />
    </>
  )
}
