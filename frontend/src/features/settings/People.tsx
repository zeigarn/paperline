import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserPlus } from 'lucide-react'
import { useState } from 'react'
import { client, fieldErrors, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useMe, useUsers } from '../../api/queries'
import { t } from '../../i18n'
import { Button, Dialog, ErrorNote, Field, Loading } from '../../ui/kit'
import { useNotify } from '../../ui/notices'
import { ALL_ROLES, ROLES } from './roles'
import type { Role } from './roles'

type User = Schemas['UserOut']

export function People() {
  const users = useUsers()
  // "new" adds a person, a user changes this one.
  const [open, setOpen] = useState<User | 'new' | null>(null)
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2>{t('People')}</h2>
        <Button tone="primary" onClick={() => setOpen('new')}>
          <UserPlus size={17} aria-hidden />
          {t('Add person')}
        </Button>
      </div>
      {users.isPending ? (
        <Loading what="people" />
      ) : users.isError ? (
        <ErrorNote error={users.error} retry={() => void users.refetch()} />
      ) : (
        <ul className="border-t border-rule">
          {users.data.map((user) => (
            <li
              key={user.id}
              className="flex flex-wrap items-center gap-x-8 gap-y-1 border-b border-rule py-4"
            >
              <div className="min-w-0 flex-1 basis-60">
                <p className="font-semibold">
                  {user.display_name}
                  {!user.is_active && (
                    <span className="font-normal text-ink-soft">, {t('cannot sign in')}</span>
                  )}
                </p>
                <p className="wrap-anywhere text-ink-soft">{user.email}</p>
              </div>
              <p className="min-w-0 flex-1 basis-40">
                {user.roles.map((role) => ROLES[role]?.label ?? role).join(', ')}
              </p>
              <Button
                aria-label={t('Change {name}', { name: user.display_name })}
                onClick={() => setOpen(user)}
              >
                {t('Change')}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {open && <PersonDialog user={open === 'new' ? null : open} onClose={() => setOpen(null)} />}
    </>
  )
}

function PersonDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const isMe = useMe().data?.id === user?.id
  const [name, setName] = useState(user?.display_name ?? '')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [roles, setRoles] = useState<Role[]>(() =>
    user ? ALL_ROLES.filter((role) => user.roles.includes(role)) : ['operator'],
  )
  const [active, setActive] = useState(user?.is_active ?? true)
  const queries = useQueryClient()
  const notify = useNotify()
  const save = useMutation({
    mutationFn: () =>
      user
        ? send(
            client.PATCH('/api/v1/users/{user_id}', {
              params: { path: { user_id: user.id } },
              body: {
                display_name: name,
                roles,
                is_active: active,
                password: password || undefined,
              },
            }),
          )
        : send(
            client.POST('/api/v1/users', { body: { display_name: name, email, password, roles } }),
          ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: ['users'] })
      void queries.invalidateQueries({ queryKey: ['me'] })
      notify(user ? t('Changes saved') : t('{name} was added', { name }))
      onClose()
    },
  })
  const errors = fieldErrors(save.error)
  const known = ['display_name', 'email', 'password'].some((field) => errors[field])

  return (
    <Dialog title={user ? user.display_name : t('Add person')} onClose={onClose}>
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate()
        }}
      >
        {save.isError && !known && <ErrorNote error={save.error} />}
        <Field label={t('Name')} error={errors.display_name}>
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
        {!user && (
          <Field label={t('Email')} error={errors.email}>
            {(props) => (
              <input
                {...props}
                className="input"
                type="email"
                autoComplete="off"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            )}
          </Field>
        )}
        <Field
          label={user ? t('New password') : t('First password')}
          optional={user !== null}
          hint={
            user
              ? t('At least 12 characters. It ends all sessions of this person.')
              : t('At least 12 characters. Tell it to the person, who can change it later.')
          }
          error={errors.password}
        >
          {(props) => (
            <input
              {...props}
              className="input"
              type="password"
              autoComplete="new-password"
              required={!user}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          )}
        </Field>
        <fieldset>
          <legend className="mb-1.5 font-medium">{t('Roles')}</legend>
          <div className="space-y-1.5">
            {ALL_ROLES.map((role) => (
              <label
                key={role}
                className="flex cursor-pointer gap-3 rounded-panel bg-well px-4 py-3 has-checked:bg-stamp-pale has-disabled:cursor-not-allowed"
              >
                <input
                  type="checkbox"
                  className="mt-0.5 size-4.5 shrink-0"
                  checked={roles.includes(role)}
                  disabled={isMe && role === 'administrator'}
                  onChange={(event) =>
                    setRoles((current) =>
                      ALL_ROLES.filter((item) =>
                        item === role ? event.target.checked : current.includes(item),
                      ),
                    )
                  }
                />
                <span>
                  <span className="block font-medium">{ROLES[role]?.label}</span>
                  <span className="block text-small text-ink-soft">{ROLES[role]?.can}</span>
                </span>
              </label>
            ))}
          </div>
          {roles.length === 0 && (
            <p className="mt-1.5 text-small font-medium text-bad">
              {t('Choose at least one role.')}
            </p>
          )}
        </fieldset>
        {user && !isMe && (
          <label className="flex cursor-pointer items-center justify-between gap-4">
            <span>
              <span className="block font-medium">{t('Can sign in')}</span>
              <span className="block text-small text-ink-soft">
                {t('Switching it off ends all sessions. The history stays.')}
              </span>
            </span>
            <input
              type="checkbox"
              role="switch"
              className="switch"
              checked={active}
              onChange={(event) => setActive(event.target.checked)}
            />
          </label>
        )}
        {isMe && (
          <p className="text-small text-ink-soft">
            {t('This is your own account. Another administrator can take away your access.')}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>{t('Close')}</Button>
          <Button
            type="submit"
            tone="primary"
            busy={save.isPending}
            disabled={save.isPending || roles.length === 0}
          >
            {user ? t('Save changes') : t('Add person')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
