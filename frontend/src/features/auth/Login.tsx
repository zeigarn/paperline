import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { client, send } from '../../api/client'
import { Logo } from '../../ui/Logo'
import { Button, ErrorNote, Field } from '../../ui/kit'
import { Paper } from './Paper'

export function Login() {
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
    document.title = 'Sign in | Paperline'
  }, [])

  return (
    <main className="grid min-h-dvh overflow-hidden lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <div className="mx-auto flex w-full max-w-[30rem] flex-col justify-center px-6 py-12">
        <p className="flex items-center gap-2.5 text-[1.2rem] font-semibold tracking-[-0.02em]">
          <Logo size={32} />
          Paperline
        </p>
        <h1 className="mt-10 text-[2.5rem] leading-[1.06] sm:text-[2.95rem]">
          Nothing leaves the office unsigned
        </h1>
        <p className="mt-4 text-[1.0625rem] text-ink-soft">
          Models read your documents and propose values. Rules check them. A person decides.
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
            Sign in
          </h2>
          {login.isError && <ErrorNote error={login.error} />}
          <Field label="Email">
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
          <Field label="Password">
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
            Sign in
          </Button>
          <p className="text-small text-ink-soft">
            No account yet? An administrator can create one for you.
          </p>
        </form>
      </div>
      <div className="grid place-items-center max-lg:hidden">
        <Paper />
      </div>
    </main>
  )
}
