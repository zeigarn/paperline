import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { client, fieldErrors, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useDestinations } from '../../api/queries'
import { t } from '../../i18n'
import { fromServer } from '../../i18n/server'
import { StatusIcon } from '../../ui/Status'
import { Button, Dialog, Empty, ErrorNote, Field, Loading } from '../../ui/kit'
import { useNotify } from '../../ui/notices'

type Destination = Schemas['DestinationOut']

export function Destinations() {
  const destinations = useDestinations()
  const [adding, setAdding] = useState(false)
  return (
    <>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-[62ch]">
          <h2>{t('Webhook destinations')}</h2>
          <p className="mt-1 text-ink-soft">
            {t(
              'Workflows can only send to these addresses. Whatever a model proposed needs an approval first.',
            )}
          </p>
        </div>
        <Button tone="primary" onClick={() => setAdding(true)}>
          <Plus size={17} aria-hidden />
          {t('Add destination')}
        </Button>
      </div>
      {destinations.isPending ? (
        <Loading what="destinations" />
      ) : destinations.isError ? (
        <ErrorNote error={destinations.error} retry={() => void destinations.refetch()} />
      ) : destinations.data.length === 0 ? (
        <Empty title={t('There are no destinations yet')}>
          {t('Add the address of the system that should receive approved values.')}
        </Empty>
      ) : (
        <ul className="border-t border-rule">
          {destinations.data.map((item) => (
            <Row key={item.id} item={item} />
          ))}
        </ul>
      )}
      {adding && <AddDialog onClose={() => setAdding(false)} />}
    </>
  )
}

const byId = (item: Destination) => ({ params: { path: { destination_id: item.id } } })

function Row({ item }: { item: Destination }) {
  const [renaming, setRenaming] = useState(false)
  const queries = useQueryClient()
  const notify = useNotify()
  const test = useMutation({
    mutationFn: () => send(client.POST('/api/v1/destinations/{destination_id}/test', byId(item))),
  })
  const toggle = useMutation({
    mutationFn: (is_active: boolean) =>
      send(
        client.PATCH('/api/v1/destinations/{destination_id}', {
          ...byId(item),
          body: { is_active },
        }),
      ),
    onSuccess: (updated) => {
      void queries.invalidateQueries({ queryKey: ['destinations'] })
      notify(
        updated.is_active
          ? t('{name} can receive', { name: updated.name })
          : t('{name} is paused', { name: updated.name }),
      )
    },
  })
  return (
    <li className="border-b border-rule py-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-64">
          <p className="font-semibold">{item.name}</p>
          <p className="wrap-anywhere text-ink-soft">{item.origin}</p>
          <p className="text-small wrap-anywhere text-ink-soft">
            {item.secret_name
              ? t('Signed with {name}', { name: item.secret_name })
              : t('Not signed')}
          </p>
        </div>
        <label className="flex cursor-pointer items-center gap-2.5">
          <input
            type="checkbox"
            role="switch"
            className="switch"
            aria-label={t('Send to {name}', { name: item.name })}
            checked={toggle.isPending ? toggle.variables : item.is_active}
            disabled={toggle.isPending}
            onChange={(event) => toggle.mutate(event.target.checked)}
          />
          <span aria-hidden className="w-14 text-ink-soft">
            {item.is_active ? t('Active') : t('Paused')}
          </span>
        </label>
        <div className="flex gap-2">
          <Button
            aria-label={t('Rename {name}', { name: item.name })}
            onClick={() => setRenaming(true)}
          >
            {t('Rename')}
          </Button>
          <Button
            busy={test.isPending}
            aria-label={t('Send a test to {name}', { name: item.name })}
            onClick={() => test.mutate()}
          >
            {t('Send a test')}
          </Button>
        </div>
      </div>
      {toggle.isError && <ErrorNote error={toggle.error} />}
      {test.isError && <ErrorNote error={test.error} />}
      <div role="status">
        {test.data && (
          <p className="mt-3 flex items-start gap-2">
            <span className="mt-0.5">
              <StatusIcon status={test.data.delivered ? 'succeeded' : 'failed'} />
            </span>
            {fromServer(test.data.message)}
          </p>
        )}
      </div>
      {renaming && <RenameDialog item={item} onClose={() => setRenaming(false)} />}
    </li>
  )
}

function RenameDialog({ item, onClose }: { item: Destination; onClose: () => void }) {
  const [name, setName] = useState(item.name)
  const queries = useQueryClient()
  const notify = useNotify()
  const save = useMutation({
    mutationFn: () =>
      send(
        client.PATCH('/api/v1/destinations/{destination_id}', { ...byId(item), body: { name } }),
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: ['destinations'] })
      notify(t('Changes saved'))
      onClose()
    },
  })
  return (
    <Dialog title={t('Rename {name}', { name: item.name })} onClose={onClose}>
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate()
        }}
      >
        {save.isError && <ErrorNote error={save.error} />}
        <Field
          label={t('Name')}
          hint={t(
            'The address cannot change, because published workflows rely on it. For another address, add a new destination.',
          )}
        >
          {(props) => (
            <input
              {...props}
              className="input"
              required
              maxLength={100}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>{t('Close')}</Button>
          <Button type="submit" tone="primary" busy={save.isPending}>
            {t('Save changes')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

function AddDialog({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState('')
  const [url, setUrl] = useState('https://')
  const [secret, setSecret] = useState('')
  const queries = useQueryClient()
  const notify = useNotify()
  const add = useMutation({
    mutationFn: () =>
      send(
        client.POST('/api/v1/destinations', {
          body: { name, url, secret_name: secret || null },
        }),
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: ['destinations'] })
      notify(t('{name} was added', { name }))
      onClose()
    },
  })
  const errors = fieldErrors(add.error)
  const known = ['name', 'url', 'secret_name'].some((field) => errors[field])
  return (
    <Dialog title={t('Add destination')} onClose={onClose}>
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault()
          add.mutate()
        }}
      >
        {add.isError && !known && <ErrorNote error={add.error} />}
        <Field label={t('Name')} error={errors.name}>
          {(props) => (
            <input
              {...props}
              className="input"
              required
              maxLength={100}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
        <Field
          label={t('Address')}
          hint={t(
            'Must begin with https:// and be reachable on the public internet. It cannot be changed later.',
          )}
          error={errors.url}
        >
          {(props) => (
            <input
              {...props}
              className="input"
              type="url"
              required
              maxLength={2000}
              value={url}
              onChange={(event) => setUrl(event.target.value)}
            />
          )}
        </Field>
        <Field
          label={t('Name of the signing key')}
          optional
          hint={t(
            'The key itself stays on the server, in an environment variable whose name begins with WEBHOOK_SECRET_. With a key, the receiver can check that a message is really from here.',
          )}
          error={
            errors.secret_name &&
            t(
              'Use a name such as WEBHOOK_SECRET_ACCOUNTING, with capital letters, digits and underscores.',
            )
          }
        >
          {(props) => (
            <input
              {...props}
              className="input"
              maxLength={80}
              placeholder="WEBHOOK_SECRET_ACCOUNTING"
              value={secret}
              onChange={(event) => setSecret(event.target.value)}
            />
          )}
        </Field>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>{t('Close')}</Button>
          <Button type="submit" tone="primary" busy={add.isPending}>
            {t('Add destination')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
