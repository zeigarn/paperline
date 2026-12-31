import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { client, send } from '../../api/client'
import { t, useLanguage } from '../../i18n'
import { LanguageChoice } from '../../ui/LanguageChoice'
import { Button, ErrorNote, Field } from '../../ui/kit'
import { Invoice } from './Invoice'

export function Login() {
  const language = useLanguage()
  const queries = useQueryClient()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const login = useMutation({
    mutationFn: () => send(client.POST('/api/v1/auth/login', { body: { email, password } })),
    onSuccess: (me) => {
      // Data of the previous user. The query "me" stays, because this page is waiting for it.
      queries.removeQueries({ predicate: (query) => query.queryKey[0] !== 'me' })
      queries.setQueryData(['me'], me)
    },
  })
  useEffect(() => {
    document.title = `${t('Sign in')} | Paperline`
  }, [language])

  return (
    <main className="grid min-h-dvh overflow-hidden lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <div className="mx-auto flex w-full max-w-[30rem] flex-col justify-center px-6 py-12">
        <div className="flex items-center justify-between gap-6">
          <p className="text-[1.75rem] tracking-[-0.018em]">Paperline</p>
          <LanguageChoice />
        </div>
        <h1 className="mt-10 text-[2.75rem] leading-[1.02] sm:text-[3.75rem]">
          {t('No model decides what leaves the office')}
        </h1>
        <p className="mt-5 text-[1.1875rem] text-ink-soft">
          {t('Models read your documents and propose values. Rules check them. A person decides.')}
        </p>
        <form
          aria-labelledby="sign-in"
          className="mt-9 space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            login.mutate()
          }}
        >
          <h2 id="sign-in" className="sr-only">
            {t('Sign in')}
          </h2>
          {login.isError && <ErrorNote error={login.error} />}
          <Field label={t('Email')}>
            {(props) => (
              <input
                {...props}
                className="input"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            )}
          </Field>
          <Field label={t('Password')}>
            {(props) => (
              <input
                {...props}
                className="input"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            )}
          </Field>
          <Button
            type="submit"
            tone="primary"
            busy={login.isPending}
            className="mt-1 min-h-11 w-full"
          >
            {t('Sign in')}
          </Button>
          <p className="text-small text-ink-soft">
            {t('No account yet? An administrator can create one for you.')}
          </p>
        </form>
      </div>
      <div className="grid place-items-center max-lg:hidden">
        <Invoice />
      </div>
    </main>
  )
}
