import { NavLink, Outlet, useLocation } from 'react-router'
import { useCan } from '../../api/queries'
import { PageHead, Paper, useChosenInView } from '../../ui/kit'

/** One area with several pages. People without more rights only have their own account. */
export function SettingsLayout() {
  const row = useChosenInView<HTMLDivElement>(useLocation().pathname)
  const sections = [
    { to: '/settings', label: 'Account', shown: true },
    { to: '/settings/people', label: 'People', shown: useCan('user:manage') },
    { to: '/settings/destinations', label: 'Destinations', shown: useCan('destination:manage') },
    { to: '/settings/system', label: 'System', shown: useCan('system:read') },
    { to: '/settings/activity', label: 'Activity', shown: useCan('audit:read') },
  ].filter((section) => section.shown)
  return (
    <>
      <PageHead title="Settings" />
      {sections.length > 1 && (
        <nav aria-label="Settings" className="mb-7">
          <div ref={row} className="choice">
            {sections.map(({ to, label }) => (
              <NavLink key={to} to={to} end>
                {label}
              </NavLink>
            ))}
          </div>
        </nav>
      )}
      <Paper className="max-w-5xl">
        <Outlet />
      </Paper>
    </>
  )
}
