import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { client, send } from './client'
import type { Schemas } from './client'

export type RunStatus = Schemas['RunStatus']
export const ACTIVE_POLL_MS = 2000
const QUIET_POLL_MS = 15_000

export const isActive = (status: string) => status === 'running' || status === 'waiting'

export function useMe() {
  return useQuery({
    queryKey: ['me'],
    queryFn: () => send(client.GET('/api/v1/auth/me')),
    staleTime: 60_000,
    retry: false,
  })
}

/** True if the signed-in user has the permission. The server checks it again in any case. */
export function useCan(permission: string): boolean {
  return useMe().data?.permissions.includes(permission) ?? false
}

export function useRuns(filter: { status?: RunStatus; workflow_id?: string }) {
  return useInfiniteQuery({
    queryKey: ['runs', filter],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      send(client.GET('/api/v1/runs', { params: { query: { ...filter, cursor: pageParam } } })),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    refetchInterval: (query) =>
      query.state.data?.pages.some((page) => page.items.some((run) => run.status === 'running'))
        ? ACTIVE_POLL_MS
        : QUIET_POLL_MS,
  })
}

export function useRun(id: string) {
  return useQuery({
    queryKey: ['run', id],
    queryFn: () => send(client.GET('/api/v1/runs/{run_id}', { params: { path: { run_id: id } } })),
    refetchInterval: (query) =>
      query.state.data && isActive(query.state.data.status) ? ACTIVE_POLL_MS : false,
  })
}

export function useRunEvents(id: string, active: boolean) {
  return useQuery({
    queryKey: ['run-events', id],
    queryFn: async () => {
      const events: Schemas['EventOut'][] = []
      let cursor: number | undefined
      do {
        const page = await send(
          client.GET('/api/v1/runs/{run_id}/events', {
            params: { path: { run_id: id }, query: { cursor, limit: 100 } },
          }),
        )
        events.push(...page.items)
        cursor = page.next_cursor ? Number(page.next_cursor) : undefined
      } while (cursor !== undefined)
      return events
    },
    refetchInterval: active ? ACTIVE_POLL_MS : false,
  })
}

export function useApprovals(state: 'pending' | 'closed', enabled = true) {
  return useInfiniteQuery({
    queryKey: ['approvals', state],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      send(client.GET('/api/v1/approvals', { params: { query: { state, cursor: pageParam } } })),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    refetchInterval: QUIET_POLL_MS,
    enabled,
  })
}

export function useApproval(id: string) {
  return useQuery({
    queryKey: ['approval', id],
    queryFn: () =>
      send(
        client.GET('/api/v1/approvals/{approval_id}', { params: { path: { approval_id: id } } }),
      ),
    // The values must not change under the eyes of the approver.
    staleTime: Infinity,
  })
}

export function useWorkflows(archived = false) {
  return useQuery({
    queryKey: ['workflows', { archived }],
    queryFn: () => send(client.GET('/api/v1/workflows', { params: { query: { archived } } })),
  })
}

const byId = (id: string) => ({ params: { path: { workflow_id: id } } })

export function useWorkflow(id: string) {
  return useQuery({
    queryKey: ['workflow', id],
    queryFn: () => send(client.GET('/api/v1/workflows/{workflow_id}', byId(id))),
  })
}

/** The draft with its revision and the problems that prevent publishing. */
export function useDraft(id: string) {
  return useQuery({
    queryKey: ['draft', id],
    queryFn: () => send(client.GET('/api/v1/workflows/{workflow_id}/draft', byId(id))),
    // The editor works on its own copy. A new one is only loaded when the editor opens.
    staleTime: Infinity,
    gcTime: 0,
    refetchOnReconnect: false,
  })
}

export function useNodeTypes() {
  return useQuery({
    queryKey: ['node-types'],
    queryFn: () => send(client.GET('/api/v1/node-types')),
    staleTime: Infinity,
  })
}

export function useDestinations() {
  return useQuery({
    queryKey: ['destinations'],
    queryFn: () => send(client.GET('/api/v1/destinations')),
  })
}

export function useVersions(id: string) {
  return useQuery({
    queryKey: ['workflow', id, 'versions'],
    queryFn: () => send(client.GET('/api/v1/workflows/{workflow_id}/versions', byId(id))),
  })
}

export function useVersion(id: string, number: number | null) {
  return useQuery({
    queryKey: ['workflow', id, 'versions', number],
    enabled: number !== null,
    staleTime: Infinity, // published versions never change
    queryFn: () =>
      send(
        client.GET('/api/v1/workflows/{workflow_id}/versions/{number}', {
          params: { path: { workflow_id: id, number: number ?? 0 } },
        }),
      ),
  })
}

export interface Period {
  days: number
  workflow_id: string | undefined
}

/** A day begins at midnight where the reader is. */
const inPeriod = (period: Period) => ({
  params: {
    query: { ...period, time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone },
  },
})

export function useOverview(period: Period) {
  return useQuery({
    queryKey: ['overview', period],
    queryFn: () => send(client.GET('/api/v1/metrics/overview', inPeriod(period))),
    placeholderData: keepPreviousData,
    refetchInterval: QUIET_POLL_MS,
  })
}

export function useStepNumbers(period: Period) {
  return useQuery({
    queryKey: ['step-numbers', period],
    queryFn: () => send(client.GET('/api/v1/metrics/steps', inPeriod(period))),
    placeholderData: keepPreviousData,
    refetchInterval: QUIET_POLL_MS,
  })
}

export function useSystemStatus() {
  return useQuery({
    queryKey: ['system'],
    queryFn: () => send(client.GET('/api/v1/system/status')),
    refetchInterval: 5000,
  })
}

export function useUsers() {
  return useQuery({ queryKey: ['users'], queryFn: () => send(client.GET('/api/v1/users')) })
}

export function useAuditEvents(action: string) {
  return useInfiniteQuery({
    queryKey: ['audit', action],
    initialPageParam: undefined as number | undefined,
    queryFn: ({ pageParam }) =>
      send(
        client.GET('/api/v1/audit-events', {
          params: { query: { action: action || undefined, cursor: pageParam } },
        }),
      ),
    getNextPageParam: (page) => (page.next_cursor ? Number(page.next_cursor) : undefined),
  })
}

export function useRecords(collection: string) {
  return useInfiniteQuery({
    queryKey: ['records', collection],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      send(
        client.GET('/api/v1/records', {
          params: { query: { collection: collection || undefined, cursor: pageParam } },
        }),
      ),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  })
}
