import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { client, send } from '../../api/client'
import { Button, ErrorNote, Field } from '../../ui/kit'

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
    <main className="mx-auto grid min-h-dvh max-w-5xl items-center gap-x-16 gap-y-8 px-6 py-10 md:grid-cols-[1.1fr_1fr]">
      <div>
        <p className="text-2xl font-bold [font-stretch:118%]">Paperline</p>
        <h1 className="mt-5 max-w-[16ch] text-[2.6rem] leading-[1.08]">
          Nothing leaves the office unsigned
        </h1>
        <p className="mt-4 max-w-[46ch] text-ink-soft">
          Models read your documents and propose values. Rules check them. A person decides, and
          every step is on record.
        </p>
      </div>
      <form
        className="sheet space-y-4 p-6"
        onSubmit={(event) => {
          event.preventDefault()
          login.mutate()
        }}
      >
        <h2>Sign in</h2>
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
        <Button type="submit" tone="primary" busy={login.isPending} className="w-full">
          Sign in
        </Button>
        <p className="text-[0.93rem] text-ink-soft">
          No account yet? An administrator can create one for you.
        </p>
      </form>
    </main>
  )
}
