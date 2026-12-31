import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  ChartNoAxesColumn,
  Files,
  LogOut,
  Menu,
  Play,
  Settings,
  UserRoundPen,
  Workflow,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Suspense, useEffect, useEffectEvent, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigationType, NavigationType } from 'react-router'
import { ApiError, client, send } from '../../api/client'
import { useApprovals, useCan, useMe } from '../../api/queries'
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
    <div className="min-h-dvh md:grid md:grid-cols-[14.5rem_minmax(0,1fr)]">
      <a
        href="#content"
        className="sr-only z-50 rounded bg-sheet px-4 py-2 focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to the content
      </a>
      <Navigation name={me.data.display_name} roles={me.data.roles} />
      <main id="content" className="min-w-0">
        <Suspense fallback={<Loading what="the page" />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}

/** The space around every page except the editor, which uses the whole screen. */
export function Page() {
  return (
    <div className="px-4 pt-5 pb-16 md:px-9 md:pt-8">
      <Outlet />
    </div>
  )
}

function Navigation({ name, roles }: { name: string; roles: string[] }) {
  const [open, setOpen] = useState(false)
  const queries = useQueryClient()
  const approver = useCan('approval:decide')
  const reader = useCan('record:read')
  const pending = useApprovals('pending', approver)
  const waiting = pending.data?.pages[0]?.items.filter((item) => item.can_decide).length ?? 0
  const more = pending.data?.pages[0]?.next_cursor ? '+' : ''

  const logout = useMutation({
    mutationFn: () => send(client.POST('/api/v1/auth/logout')),
    onSettled: () => {
      queries.clear()
      window.location.assign('/')
    },
  })

  return (
    <header className="border-rule-strong/60 md:sticky md:top-0 md:h-dvh md:border-r">
      <div className="flex items-center justify-between px-4 pt-3.5 md:px-6 md:pt-7">
        <NavLink to="/" className="text-xl font-bold text-ink [font-stretch:118%]">
          Paperline
        </NavLink>
        <button
          type="button"
          className="button md:hidden"
          aria-expanded={open}
          aria-controls="navigation"
          onClick={() => setOpen(!open)}
        >
          <Menu size={18} aria-hidden />
          Menu
        </button>
      </div>
      <nav
        id="navigation"
        aria-label="Main"
        onClick={(event) => {
          // On a small screen, following a link closes the menu.
          if ((event.target as Element).closest('a')) setOpen(false)
        }}
        className={`${open ? 'flex' : 'hidden'} flex-col gap-0.5 px-2 pt-3 pb-4 md:flex md:h-[calc(100dvh-4.6rem)] md:px-3 md:pt-6`}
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
        <div className="mt-3 border-t border-rule px-3 pt-3 md:mt-auto">
          <p className="font-medium">{name}</p>
          <p className="text-[0.93rem] text-ink-soft first-letter:uppercase">{roles.join(', ')}</p>
          <button
            type="button"
            className="button button-quiet mt-1.5 -ml-2"
            onClick={() => logout.mutate()}
          >
            <LogOut size={16} aria-hidden />
            Sign out
          </button>
        </div>
      </nav>
    </header>
  )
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
      className={({ isActive }) =>
        `flex items-center gap-2.5 rounded px-3 py-2 font-medium no-underline hover:no-underline ${
          isActive
            ? 'bg-sheet text-stamp shadow-[inset_3px_0_0_var(--color-stamp)]'
            : 'text-ink hover:bg-ledger-deep'
        }`
      }
    >
      <Icon size={18} aria-hidden />
      <span className="flex-1">{label}</span>
      {badge && (
        <span className="rounded-full bg-person px-2 text-[0.87rem] font-semibold text-white">
          {badge}
          <span className="sr-only"> waiting for you</span>
        </span>
      )}
    </NavLink>
  )
}
