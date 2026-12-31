import { createContext, use, useCallback, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

const Notify = createContext<(message: string) => void>(() => undefined)

/** Confirms an action, for example "Published version 3". Read aloud by screen readers. */
export const useNotify = () => use(Notify)

export function Notices({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState('')
  const notify = useCallback((next: string) => {
    setMessage(next)
    window.setTimeout(() => setMessage((current) => (current === next ? '' : current)), 5000)
  }, [])
  const area = useMemo(
    () => (
      <div
        role="status"
        className="pointer-events-none fixed inset-x-4 bottom-24 z-50 flex justify-center md:bottom-7"
      >
        {message && (
          <p className="rounded-control bg-ink px-5 py-2.5 font-medium text-desk shadow-float">
            {message}
          </p>
        )}
      </div>
    ),
    [message],
  )
  return (
    <Notify value={notify}>
      {children}
      {area}
    </Notify>
  )
}
