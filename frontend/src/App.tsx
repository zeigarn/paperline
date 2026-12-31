import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy } from 'react'
import { Link, Route, Routes } from 'react-router'
import { ApiError } from './api/client'
import { ApprovalList } from './features/approvals/ApprovalList'
import { ApprovalPage } from './features/approvals/ApprovalPage'
import { Page, Shell } from './features/auth/Shell'
import { Overview } from './features/overview/Overview'
import { RecordList } from './features/records/RecordList'
import { RunList } from './features/runs/RunList'
import { RunPage } from './features/runs/RunPage'
import { Account } from './features/settings/Account'
import { Activity } from './features/settings/Activity'
import { Destinations } from './features/settings/Destinations'
import { People } from './features/settings/People'
import { SettingsLayout } from './features/settings/SettingsLayout'
import { System } from './features/settings/System'
import { WorkflowList } from './features/workflows/WorkflowList'
import { WorkflowPage } from './features/workflows/WorkflowPage'
import { rich, t, useLanguage } from './i18n'
import { PageHead } from './ui/kit'
import { Notices } from './ui/notices'

// The editor needs a large library, which nobody has to load for an approval.
const EditorPage = lazy(() => import('./features/editor/EditorPage'))

export function makeQueryClient(): QueryClient {
  // A session can end at any time. Asking again who is signed in then shows the login.
  const onError = (error: unknown) => {
    if (error instanceof ApiError && error.code === 'NOT_SIGNED_IN')
      void queries.resetQueries({ queryKey: ['me'] })
  }
  const queries: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => {
        if (query.queryKey[0] !== 'me') onError(error)
      },
    }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        staleTime: 1000,
        // An answer such as "not found" does not change by asking again.
        retry: (times, error) =>
          times < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  })
  return queries
}

export function App({ queries }: { queries: QueryClient }) {
  useLanguage()
  return (
    <QueryClientProvider client={queries}>
      <Notices>
        <Routes>
          <Route element={<Shell />}>
            <Route path="workflows/:id/edit" element={<EditorPage />} />
            <Route element={<Page />}>
              <Route index element={<Overview />} />
              <Route path="approvals" element={<ApprovalList />} />
              <Route path="approvals/:id" element={<ApprovalPage />} />
              <Route path="runs" element={<RunList />} />
              <Route path="runs/:id" element={<RunPage />} />
              <Route path="workflows" element={<WorkflowList />} />
              <Route path="workflows/:id" element={<WorkflowPage />} />
              <Route path="records" element={<RecordList />} />
              <Route path="settings" element={<SettingsLayout />}>
                <Route index element={<Account />} />
                <Route path="people" element={<People />} />
                <Route path="destinations" element={<Destinations />} />
                <Route path="system" element={<System />} />
                <Route path="activity" element={<Activity />} />
              </Route>
              <Route path="*" element={<NotFound />} />
            </Route>
          </Route>
        </Routes>
      </Notices>
    </QueryClientProvider>
  )
}

function NotFound() {
  return (
    <PageHead title={t('This page does not exist')}>
      {rich('Go back to the {overview}.', { overview: <Link to="/">{t('overview')}</Link> })}
    </PageHead>
  )
}
