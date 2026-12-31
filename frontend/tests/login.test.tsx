import { screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { open, problem, signedIn } from './app'

test('signing in opens the page that was asked for', async () => {
  let session = false
  const { user } = open('/runs', {
    'GET /api/v1/auth/me': () =>
      session ? signedIn('operator') : problem(401, 'Sign in first.', { code: 'NOT_SIGNED_IN' }),
    'POST /api/v1/auth/login': (body) => {
      expect(body).toEqual({ email: 'olive@example.test', password: 'a long test phrase' })
      session = true
      return signedIn('operator')
    },
  })
  await user.type(await screen.findByLabelText('Email'), 'olive@example.test')
  await user.type(screen.getByLabelText('Password'), 'a long test phrase')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(await screen.findByRole('heading', { name: 'Runs' })).toBeVisible()
  expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
})

test('a wrong password is explained and the form stays', async () => {
  const { user } = open('/', {
    'GET /api/v1/auth/me': problem(401, 'Sign in first.', { code: 'NOT_SIGNED_IN' }),
    'POST /api/v1/auth/login': problem(401, 'Email or password is wrong.'),
  })
  await user.type(await screen.findByLabelText('Email'), 'olive@example.test')
  await user.type(screen.getByLabelText('Password'), 'wrong')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is wrong.')
  expect(screen.getByLabelText('Email')).toHaveValue('olive@example.test')
})

test('a session that ends in the background leads back to the login', async () => {
  let session = true
  const { user } = open('/runs', {
    'GET /api/v1/auth/me': () =>
      session ? signedIn('operator') : problem(401, 'Sign in first.', { code: 'NOT_SIGNED_IN' }),
    'GET /api/v1/workflows': () =>
      session ? [] : problem(401, 'Sign in first.', { code: 'NOT_SIGNED_IN' }),
  })
  await screen.findByRole('heading', { name: 'Runs' })
  session = false
  await user.click(screen.getByRole('link', { name: 'Workflows' }))
  expect(await screen.findByLabelText('Password')).toBeVisible()
})
