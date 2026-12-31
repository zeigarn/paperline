import createClient from 'openapi-fetch'
import { fromServer } from '../i18n/server'
import type { components, paths } from './schema'

export type Schemas = components['schemas']
export type Problem = Schemas['Problem']

/** An answer of the server that is not a success. `messageOf` makes a text for the user of it. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly issues: Record<string, unknown>[]

  constructor(status: number, problem: Partial<Problem>) {
    super(problem.title ?? 'The server gave an unexpected answer.')
    this.name = 'ApiError'
    this.status = status
    this.code = problem.code ?? 'UNKNOWN'
    this.issues = problem.issues ?? []
  }
}

export const client = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => fetch(request),
})

interface Result<Data> {
  data?: Data
  error?: unknown
  response: Response
}

/** Turns the result of openapi-fetch into a value or an exception, as TanStack Query expects it. */
export async function send<Data>(request: Promise<Result<Data>>): Promise<Data> {
  let result: Result<Data>
  try {
    result = await request
  } catch {
    throw new ApiError(0, {
      title: 'The server cannot be reached. Check your connection.',
      code: 'NETWORK',
    })
  }
  if (!result.response.ok) {
    const problem = typeof result.error === 'object' && result.error !== null ? result.error : {}
    throw new ApiError(result.response.status, problem)
  }
  return result.data as Data
}

export function messageOf(error: unknown): string {
  return fromServer(error instanceof Error ? error.message : 'Something went wrong.')
}

/** The checks of the server speak to programmers. */
const plain = (message: string) =>
  message
    .replace(/^Value error, /, '')
    .replace(/^String should have at least (\d+) characters?$/, 'Use at least $1 characters.')
    .replace(/^String should have at most (\d+) characters?$/, 'Use at most $1 characters.')

/** Messages of the server by the path of the field, for example `input.amount`. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {}
  const result: Record<string, string> = {}
  for (const issue of error.issues) {
    if (Array.isArray(issue.path) && typeof issue.message === 'string') {
      const path = issue.path.filter((part) => part !== 'body').join('.')
      result[path] ??= fromServer(plain(issue.message))
    }
  }
  return result
}
