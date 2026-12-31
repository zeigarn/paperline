import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { vi } from 'vitest'
import type { Schemas } from '../src/api/client'
import { App, makeQueryClient } from '../src/App'

type Handler = (body: unknown, request: Request) => object | null
type Answer = object | null | Handler
export type Routes = Record<string, Answer>

/** An answer that is not a success, in the form that the API uses. */
export const problem = (status: number, title: string, more: Partial<Schemas['Problem']> = {}) =>
  new Response(JSON.stringify({ type: 'about:blank', title, status, code: 'TEST', ...more }), {
    status,
    headers: { 'content-type': 'application/problem+json' },
  })

export const person = { id: 'u1', display_name: 'Olive Example' }

const PERMISSIONS: Record<string, string[]> = {
  operator: ['workflow:read', 'workflow:edit', 'run:read', 'run:start', 'record:read'],
  approver: ['workflow:read', 'run:read', 'approval:decide'],
  administrator: [
    'workflow:edit',
    'workflow:publish',
    'record:read',
    'destination:manage',
    'user:manage',
    'audit:read',
    'system:read',
  ],
}

export function signedIn(role: keyof typeof PERMISSIONS): Schemas['Me'] {
  return {
    ...person,
    email: 'olive@example.test',
    roles: [role],
    permissions: PERMISSIONS[role] ?? [],
  }
}

const empty = { items: [], next_cursor: null }

/** Shows the application at an address. Every request must have an answer in `routes`. */
export function open(path: string, routes: Routes) {
  const all: Routes = {
    'GET /api/v1/auth/me': signedIn('operator'),
    'GET /api/v1/approvals': empty,
    'GET /api/v1/runs': empty,
    ...routes,
  }
  const unknown: string[] = []
  vi.stubGlobal('fetch', async (request: Request) => {
    const name = `${request.method} ${new URL(request.url).pathname}`
    const answer = all[name]
    if (answer === undefined) {
      unknown.push(name)
      return problem(500, `The test has no answer for ${name}`)
    }
    const text = await request.clone().text()
    const isJson = request.headers.get('content-type')?.includes('json')
    const body: unknown = isJson ? JSON.parse(text) : text
    const result = typeof answer === 'function' ? (answer as Handler)(body, request) : answer
    if (result instanceof Response) return result.clone()
    return result === null
      ? new Response(null, { status: 204 })
      : new Response(JSON.stringify(result), { headers: { 'content-type': 'application/json' } })
  })
  const view = render(
    <RouterProvider
      router={createMemoryRouter([{ path: '*', element: <App queries={makeQueryClient()} /> }], {
        initialEntries: [path],
      })}
    />,
  )
  return { ...view, user: userEvent.setup(), unknown }
}
