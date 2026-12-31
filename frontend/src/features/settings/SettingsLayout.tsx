import { NavLink, Outlet, useLocation } from 'react-router'
import { useCan } from '../../api/queries'
import { t } from '../../i18n'
import { PageHead, Paper, useChosenInView } from '../../ui/kit'

/** One area with several pages. People without more rights only have their own account. */
export function SettingsLayout() {
  const { pathname } = useLocation()
  const row = useChosenInView<HTMLDivElement>(pathname)
  const sections = [
    { to: '/settings', label: t('Account'), shown: true },
    { to: '/settings/people', label: t('People'), shown: useCan('user:manage') },
    { to: '/settings/destinations', label: t('Destinations'), shown: useCan('destination:manage') },
    { to: '/settings/system', label: t('System'), shown: useCan('system:read') },
    { to: '/settings/activity', label: t('Activity'), shown: useCan('audit:read') },
  ]
  const all = sections.map(({ to }) => to)
  const shown = sections.filter((section) => section.shown)
  const path = pathname.replace(/\/$/, '')
  const refused = all.includes(path) && !shown.some(({ to }) => to === path)
  return (
    <>
      <PageHead title={t('Settings')} />
      {shown.length > 1 && (
        <nav aria-label={t('Settings')} className="mb-7">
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
        {refused ? <p>{t('Your role does not allow you to open this page.')}</p> : <Outlet />}
      </Paper>
    </>
  )
}
