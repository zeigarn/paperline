import { useMutation } from '@tanstack/react-query'
import { LogOut } from 'lucide-react'
import { useState } from 'react'
import { client, fieldErrors, send } from '../../api/client'
import { useMe } from '../../api/queries'
import { each, t } from '../../i18n'
import { LanguageChoice } from '../../ui/LanguageChoice'
import { APPEARANCES, readAppearance, saveAppearance } from '../../ui/appearance'
import { Button, Choice, ErrorNote, Field } from '../../ui/kit'
import { useNotify } from '../../ui/notices'
import { useLogout } from '../auth/Shell'
import { ROLES } from './roles'
import { Section } from './Section'

const LABELS = { system: 'Like the system', light: 'Light', dark: 'Dark' } as const

export function Account() {
  const me = useMe().data
  const [appearance, setAppearance] = useState(readAppearance)
  const logout = useLogout()
  if (!me) return null
  return (
    <div className="max-w-4xl">
      <Section title={t('You')} note={me.email}>
        <p className="text-[1.0625rem] font-semibold">{me.display_name}</p>
        <ul className="mt-2 space-y-1.5">
          {me.roles.map((role) => (
            <li key={role}>
              <span className="font-medium first-letter:uppercase">{ROLES[role]?.label}</span>
              <span className="block text-ink-soft">{ROLES[role]?.can}</span>
            </li>
          ))}
        </ul>
        <Button className="mt-5" busy={logout.isPending} onClick={() => logout.mutate()}>
          <LogOut size={16} aria-hidden />
          {t('Sign out')}
        </Button>
      </Section>
      <Section title={t('Appearance')} note={t('Saved in this browser.')}>
        <Choice
          label={t('Appearance')}
          value={appearance}
          options={APPEARANCES.map((value) => ({ value, label: each(LABELS)[value] }))}
          onChange={(value) => {
            saveAppearance(value)
            setAppearance(value)
          }}
        />
      </Section>
      <Section title={t('Language')} note={t('Saved in this browser.')}>
        <LanguageChoice />
      </Section>
      <Section
        title={t('Password')}
        note={t('A new password ends your sessions on all other devices.')}
      >
        <PasswordForm />
      </Section>
    </div>
  )
}

function PasswordForm() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const notify = useNotify()
  const change = useMutation({
    mutationFn: () =>
      send(
        client.POST('/api/v1/auth/password', {
          body: { current_password: current, new_password: next },
        }),
      ),
    onSuccess: () => {
      setCurrent('')
      setNext('')
      notify(t('Password changed'))
    },
  })
  const errors = fieldErrors(change.error)
  return (
    <form
      className="max-w-sm space-y-4"
      onSubmit={(event) => {
        event.preventDefault()
        change.mutate()
      }}
    >
      {change.isError && !errors.new_password && <ErrorNote error={change.error} />}
      <Field label={t('Current password')}>
        {(props) => (
          <input
            {...props}
            className="input"
            type="password"
            autoComplete="current-password"
            required
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
          />
        )}
      </Field>
      <Field
        label={t('New password')}
        hint={t('At least 12 characters.')}
        error={errors.new_password}
      >
        {(props) => (
          <input
            {...props}
            className="input"
            type="password"
            autoComplete="new-password"
            required
            value={next}
            onChange={(event) => setNext(event.target.value)}
          />
        )}
      </Field>
      <Button type="submit" busy={change.isPending}>
        {t('Change password')}
      </Button>
    </form>
  )
}
