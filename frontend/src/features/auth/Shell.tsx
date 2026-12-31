import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ChartNoAxesColumn, Files, Play, Settings, UserRoundPen, Workflow } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Suspense, useEffect, useEffectEvent } from 'react'
import {
  NavLink,
  Outlet,
  useLocation,
  useNavigationType,
  NavigationType,
  useMatch,
} from 'react-router'
import { ApiError, client, send } from '../../api/client'
import { useApprovals, useCan, useMe } from '../../api/queries'
import { lower, t } from '../../i18n'
import { PageBoundary } from '../../ui/PageBoundary'
import { ErrorNote, Loading } from '../../ui/kit'
import { ROLES } from '../settings/roles'
import { Login } from './Login'

/** Everything behind the login. */
export function Shell() {
  const me = useMe()
  const { pathname } = useLocation()
  const navigation = useNavigationType()
  const toTop = useEffectEvent(() => {
    // Going back keeps the position, following a link starts at the top.
    if (navigation !== NavigationType.Pop) window.scrollTo(0, 0)
  })
  useEffect(() => toTop(), [pathname])
  if (me.isPending) return <Loading what="your account" />
  if (me.error instanceof ApiError && me.error.status === 401) return <Login />
  if (me.isError)
    return (
      <div className="p-6">
        <ErrorNote error={me.error} retry={() => void me.refetch()} />
      </div>
    )
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#content"
        className="sr-only z-50 rounded-control bg-ink px-5 py-2.5 text-sheet focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        {t('Skip to the content')}
      </a>
      <Navigation name={me.data.display_name} roles={me.data.roles} />
      <main id="content" className="flex min-w-0 flex-1 flex-col">
        <PageBoundary key={pathname}>
          <Suspense fallback={<Loading what="the page" />}>
            <Outlet />
          </Suspense>
        </PageBoundary>
      </main>
    </div>
  )
}

/** The space around every page except the editor, which uses the whole desk. */
export function Page() {
  return (
    <div className="mx-auto w-full max-w-[92rem] px-5 pt-5 pb-28 md:px-8 md:pt-8 md:pb-16 xl:px-12">
      <Outlet />
    </div>
  )
}

/** One line at the top of a large screen, and a bar below the page on a phone. */
function Navigation({ name, roles }: { name: string; roles: string[] }) {
  const approver = useCan('approval:decide')
  const reader = useCan('record:read')
  const pending = useApprovals('pending', approver)
  const waiting = pending.data?.pages[0]?.items.filter((item) => item.can_decide).length ?? 0
  const more = pending.data?.pages[0]?.next_cursor ? '+' : ''
  const logout = useLogout()
  // The editor uses the whole width, and its first line stands under the name.
  const wide = useMatch('/workflows/:id/edit') !== null

  return (
    <header
      className={`mx-auto flex w-full ${wide ? '' : 'max-w-[92rem]'} flex-wrap items-center gap-x-9 px-5 pt-3 md:px-8 md:pt-4 xl:px-12`}
    >
      <NavLink
        to="/"
        className="flex min-h-11 items-center text-[1.6rem] tracking-[-0.018em] text-ink no-underline hover:no-underline"
      >
        Paperline
      </NavLink>
      <nav
        aria-label={t('Main')}
        className="fixed inset-x-0 bottom-0 z-40 flex justify-around border-t border-rule bg-desk-deep px-1 pb-[env(safe-area-inset-bottom)] md:static md:justify-start md:gap-7 md:border-0 md:bg-transparent md:p-0"
      >
        {approver && (
          <Item
            to="/approvals"
            icon={UserRoundPen}
            label={t('Approvals')}
            badge={waiting ? `${waiting}${more}` : ''}
          />
        )}
        <Item to="/runs" icon={Play} label={t('Runs')} />
        <Item to="/workflows" icon={Workflow} label={t('Workflows')} />
        {reader && <Item to="/records" icon={Files} label={t('Records')} />}
        <Item to="/" icon={ChartNoAxesColumn} label={t('Overview')} />
        <Item to="/settings" icon={Settings} label={t('Settings')} />
      </nav>
      <div className="ml-auto flex min-w-0 items-center gap-5 max-lg:hidden">
        <p className="min-w-0 truncate">
          {name},{' '}
          <span className="text-ink-soft">
            {roles.map((role) => lower(ROLES[role]?.label ?? role)).join(', ')}
          </span>
        </p>
        <button type="button" className="button button-quiet px-0!" onClick={() => logout.mutate()}>
          {t('Sign out')}
        </button>
      </div>
    </header>
  )
}

export function useLogout() {
  const queries = useQueryClient()
  return useMutation({
    mutationFn: () => send(client.POST('/api/v1/auth/logout')),
    onSettled: () => {
      queries.clear()
      window.location.assign('/')
    },
  })
}

function Item({
  to,
  icon: Icon,
  label,
  badge = '',
}: {
  to: string
  icon: LucideIcon
  label: string
  badge?: string
}) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      className="relative flex min-h-14 min-w-13 flex-col items-center justify-center gap-0.5 border-t-2 border-transparent px-1 text-tiny text-ink-soft no-underline hover:text-ink hover:no-underline aria-[current=page]:border-marker aria-[current=page]:text-ink md:min-h-11 md:min-w-0 md:flex-row md:gap-1.5 md:border-t-0 md:border-b-2 md:px-0 md:text-[1.0625rem]"
    >
      <Icon strokeWidth={1.7} aria-hidden className="size-5 md:hidden" />
      <span>{label}</span>
      {badge && (
        <span className="text-ink max-md:absolute max-md:top-0.5 max-md:left-1/2 max-md:ml-3.5">
          {badge}
          <span className="sr-only"> {t('waiting for you')}</span>
        </span>
      )}
    </NavLink>
  )
}
