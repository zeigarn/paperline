import { AlertTriangle, LoaderCircle, X } from 'lucide-react'
import { useEffect, useEffectEvent, useId, useRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { NavigationType, useNavigationType } from 'react-router'
import { ApiError, messageOf } from '../api/client'
import { formatDateTime, formatFull } from '../format'

type Tone = 'primary' | 'danger' | 'quiet'

export function Button({
  tone,
  busy = false,
  className = '',
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: Tone; busy?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={rest.disabled ?? busy}
      aria-busy={busy || undefined}
      className={`button ${tone ? `button-${tone}` : ''} ${className}`}
    >
      {busy && <LoaderCircle size={16} className="turning" aria-hidden />}
      {children}
    </button>
  )
}

/** The head of a page: what it is, one sentence if needed, and what can be done here. */
export function PageHead({
  title,
  children,
  actions,
}: {
  title: string
  children?: ReactNode
  actions?: ReactNode
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const navigation = useNavigationType()
  // After following a link, the keyboard and the screen reader continue at the new page.
  const arrive = useEffectEvent(() => {
    if (navigation !== NavigationType.Pop) heading.current?.focus({ preventScroll: true })
  })
  useEffect(() => arrive(), [])
  useEffect(() => {
    document.title = `${title} | Paperline`
  }, [title])
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0 max-w-[70ch]">
        <h1 ref={heading} tabIndex={-1} className="outline-none wrap-anywhere">
          {title}
        </h1>
        {children && <div className="mt-1.5 text-ink-soft">{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-10 text-ink-soft">
      <LoaderCircle size={18} className="turning" aria-hidden />
      Loading {what}
    </p>
  )
}

export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  // "Not allowed" and "not found" stay the same, however often somebody tries.
  const final = error instanceof ApiError && [403, 404].includes(error.status)
  return (
    <div
      role="alert"
      className="my-3 flex flex-wrap items-center gap-3 rounded-[3px] border border-bad bg-bad-pale px-4 py-3"
    >
      <AlertTriangle size={18} className="shrink-0 text-bad" aria-hidden />
      <p className="min-w-0 flex-1">{messageOf(error)}</p>
      {retry && !final && <Button onClick={retry}>Try again</Button>}
    </div>
  )
}

/** Says why there is nothing here and what to do next. */
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-12 text-center">
      <p className="font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-[52ch] text-ink-soft">{children}</div>}
    </div>
  )
}

export function Time({ value }: { value: string }) {
  return (
    <time dateTime={value} title={formatFull(value)} className="whitespace-nowrap">
      {formatDateTime(value)}
    </time>
  )
}

interface FieldProps {
  label: string
  hint?: ReactNode
  error?: string
  optional?: boolean
  children: (props: {
    id: string
    'aria-invalid': boolean | undefined
    'aria-describedby': string | undefined
  }) => ReactNode
}

/** Connects a label, a hint and an error message with one input. */
export function Field({ label, hint, error, optional, children }: FieldProps) {
  const id = useId()
  const notes = [hint ? `${id}-hint` : '', error ? `${id}-error` : ''].filter(Boolean).join(' ')
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-medium">
        {label}
        {optional && <span className="font-normal text-ink-soft"> (optional)</span>}
      </label>
      {children({
        id,
        'aria-invalid': error ? true : undefined,
        'aria-describedby': notes || undefined,
      })}
      {hint && (
        <p id={`${id}-hint`} className="mt-1 text-[0.93rem] text-ink-soft">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="mt-1 text-[0.93rem] font-medium text-bad">
          {error}
        </p>
      )}
    </div>
  )
}

/** The native dialog element brings the focus trap, Escape and the inert background. */
export function Dialog({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      className={`m-auto w-[calc(100%-2rem)] rounded-md border border-rule-strong bg-sheet p-0 text-ink shadow-[0_18px_50px_-12px_rgb(25_34_46/0.45)] backdrop:bg-ink/45 ${wide ? 'max-w-3xl' : 'max-w-lg'}`}
    >
      <div className="flex items-start justify-between gap-4 border-b border-rule px-5 py-3.5">
        <h2 id={id}>{title}</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="-mr-1.5 cursor-pointer rounded p-1.5 text-ink-soft hover:bg-ledger hover:text-ink"
        >
          <X size={18} aria-hidden />
        </button>
      </div>
      <div className="px-5 py-5">{children}</div>
    </dialog>
  )
}

export function MoreButton({
  query,
}: {
  query: { hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown }
}) {
  if (!query.hasNextPage) return null
  return (
    <div className="mt-4 text-center">
      <Button busy={query.isFetchingNextPage} onClick={() => query.fetchNextPage()}>
        Show more
      </Button>
    </div>
  )
}
