import { Component } from 'react'
import type { ReactNode } from 'react'
import { t } from '../i18n'
import { Button, Notice } from './kit'

/**
 * Keeps the rest of the application alive if one page fails. The usual reason is harmless: after an
 * update, the part of the program that belongs to the page has another name on the server.
 */
export class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  override render() {
    if (!this.state.failed) return this.props.children
    return (
      <div role="alert" className="p-6 md:p-10">
        <Notice tone="bad">
          <p className="mb-3">
            {t('This page could not be shown. Paperline may have been updated in the meantime.')}
          </p>
          {/* A part that failed to load stays failed until the whole page is loaded again. */}
          <Button onClick={() => window.location.reload()}>{t('Load it again')}</Button>
        </Notice>
      </div>
    )
  }
}
