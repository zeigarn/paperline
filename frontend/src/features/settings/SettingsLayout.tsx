import { NavLink, Outlet, useLocation } from 'react-router'
import { useCan } from '../../api/queries'
import { PageHead, Paper, useChosenInView } from '../../ui/kit'

/** One area with several pages. People without more rights only have their own account. */
export function SettingsLayout() {
  const { pathname } = useLocation()
  const row = useChosenInView<HTMLDivElement>(pathname)
  const sections = [
    { to: '/settings', label: 'Account', shown: true },
    { to: '/settings/people', label: 'People', shown: useCan('user:manage') },
    { to: '/settings/destinations', label: 'Destinations', shown: useCan('destination:manage') },
    { to: '/settings/system', label: 'System', shown: useCan('system:read') },
    { to: '/settings/activity', label: 'Activity', shown: useCan('audit:read') },
  ]
  const all = sections.map(({ to }) => to)
  const shown = sections.filter((section) => section.shown)
  const path = pathname.replace(/\/$/, '')
  const refused = all.includes(path) && !shown.some(({ to }) => to === path)
  return (
    <>
      <PageHead title="Settings" />
      {shown.length > 1 && (
        <nav aria-label="Settings" className="mb-7">
          <div ref={row} className="choice">
            {shown.map(({ to, label }) => (
              <NavLink key={to} to={to} end>
                {label}
              </NavLink>
            ))}
          </div>
        </nav>
      )}
      <Paper className="max-w-5xl">
        {refused ? <p>Your role does not allow you to open this page.</p> : <Outlet />}
      </Paper>
    </>
  )
}
