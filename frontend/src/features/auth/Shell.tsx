import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  ChartNoAxesColumn,
  Files,
  LogOut,
  Play,
  Settings,
  UserRoundPen,
  Workflow,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Suspense, useEffect, useEffectEvent } from 'react'
import { NavLink, Outlet, useLocation, useNavigationType, NavigationType } from 'react-router'
import { ApiError, client, send } from '../../api/client'
import { useApprovals, useCan, useMe } from '../../api/queries'
import { Logo } from '../../ui/Logo'
import { ErrorNote, Loading } from '../../ui/kit'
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
    <div className="min-h-dvh md:grid md:grid-cols-[15rem_minmax(0,1fr)]">
      <a
        href="#content"
        className="sr-only z-50 rounded-full bg-ink px-5 py-2.5 text-sheet focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to the content
      </a>
      <Navigation name={me.data.display_name} roles={me.data.roles} />
      <main
        id="content"
        className="min-h-[calc(100dvh-3.75rem)] min-w-0 rounded-t-sheet bg-sheet md:my-2.5 md:mr-2.5 md:min-h-[calc(100dvh-1.25rem)] md:rounded-sheet"
      >
        <Suspense fallback={<Loading what="the page" />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}

/** The space around every page except the editor, which uses the whole sheet. */
export function Page() {
  return (
    <div className="mx-auto max-w-[80rem] px-5 pt-7 pb-28 md:px-10 md:pt-10 md:pb-16 xl:px-14">
      <Outlet />
    </div>
  )
}

/** Beside the sheet on a large screen, below it on a phone. */
function Navigation({ name, roles }: { name: string; roles: string[] }) {
  const approver = useCan('approval:decide')
  const reader = useCan('record:read')
  const pending = useApprovals('pending', approver)
  const waiting = pending.data?.pages[0]?.items.filter((item) => item.can_decide).length ?? 0
  const more = pending.data?.pages[0]?.next_cursor ? '+' : ''
  const logout = useLogout()

  return (
    <header className="md:sticky md:top-0 md:flex md:h-dvh md:flex-col md:px-3 md:pt-6 md:pb-4">
      <NavLink
        to="/"
        className="flex h-15 items-center gap-2.5 px-5 text-[1.15rem] font-semibold tracking-[-0.02em] text-ink no-underline hover:no-underline md:h-auto md:px-3"
      >
        <Logo />
        Paperline
      </NavLink>
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-40 flex justify-around border-t border-rule bg-sheet/90 px-1 pt-1.5 pb-[calc(0.4rem+env(safe-area-inset-bottom))] backdrop-blur-xl md:static md:mt-7 md:flex-col md:justify-start md:gap-0.5 md:border-0 md:bg-transparent md:p-0 md:backdrop-blur-none"
      >
        <Item to="/" icon={ChartNoAxesColumn} label="Overview" />
        {approver && (
          <Item
            to="/approvals"
            icon={UserRoundPen}
            label="Approvals"
            badge={waiting ? `${waiting}${more}` : ''}
          />
        )}
        <Item to="/runs" icon={Play} label="Runs" />
        <Item to="/workflows" icon={Workflow} label="Workflows" />
        {reader && <Item to="/records" icon={Files} label="Records" />}
        <Item to="/settings" icon={Settings} label="Settings" />
      </nav>
      <div className="mt-auto flex items-center gap-1 pl-3 max-md:hidden">
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{name}</p>
          <p className="truncate text-small text-ink-soft first-letter:uppercase">
            {roles.join(', ')}
          </p>
        </div>
        <button
          type="button"
          aria-label="Sign out"
          title="Sign out"
          className="icon-button hover:bg-desk-deep!"
          onClick={() => logout.mutate()}
        >
          <LogOut size={17} aria-hidden />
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
      className="group relative flex min-w-14 flex-col items-center gap-0.5 rounded-control px-1.5 py-1 text-[0.69rem] font-medium text-ink-soft no-underline hover:no-underline aria-[current=page]:text-stamp md:flex-row md:gap-3 md:px-3 md:py-2 md:text-[0.9375rem] md:text-ink md:hover:bg-desk-deep/60 md:aria-[current=page]:bg-desk-deep md:aria-[current=page]:text-ink"
    >
      <Icon
        strokeWidth={1.9}
        aria-hidden
        className="size-5.5 md:size-4.5 md:text-ink-soft md:group-aria-[current=page]:text-stamp"
      />
      <span className="md:flex-1">{label}</span>
      {badge && (
        <span className="min-w-5 rounded-full bg-person px-1.5 text-center text-tiny leading-5 font-semibold text-sheet max-md:absolute max-md:-top-0.5 max-md:left-1/2 max-md:ml-1">
          {badge}
          <span className="sr-only"> waiting for you</span>
        </span>
      )}
    </NavLink>
  )
}
