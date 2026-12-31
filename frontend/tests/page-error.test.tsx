import { screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { open } from './app'

// Like a file that the server does not have any more after an update.
vi.mock('../src/features/editor/EditorPage', () => {
  throw new Error('Failed to fetch dynamically imported module')
})

test('a page that cannot be loaded leaves the rest of the application usable', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  const { user } = open('/workflows/w1/edit', {})
  expect(await screen.findByRole('alert')).toHaveTextContent('This page could not be shown.')
  expect(screen.getByRole('button', { name: 'Load it again' })).toBeVisible()

  await user.click(screen.getByRole('link', { name: 'Runs' }))
  expect(await screen.findByRole('heading', { name: 'Runs' })).toBeVisible()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
