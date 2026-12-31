import { AlertTriangle, LoaderCircle, X } from 'lucide-react'
import { useEffect, useEffectEvent, useId, useRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { NavigationType, useNavigationType } from 'react-router'
import { ApiError, messageOf } from '../api/client'
import { formatDateTime, formatFull } from '../format'
import { t, word } from '../i18n'
import type { Text } from '../i18n'

type Tone = 'primary' | 'sign' | 'danger' | 'quiet'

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

/** A sheet on the desk, for what is read or filled in. */
export function Paper({ className = '', children }: { className?: string; children: ReactNode }) {
  return <div className={`paper px-4 py-4 sm:px-7 sm:py-6 ${className}`}>{children}</div>
}

/** The head of a page: what it is, one sentence if needed, and what can be done here. */
export function PageHead({
  title,
  name = title,
  children,
  actions,
  dense = false,
}: {
  title: string
  /** For the browser tab, if the title is a sentence. */
  name?: string
  children?: ReactNode
  actions?: ReactNode
  /** The note stands beside the title on a large screen, where the content needs the height. */
  dense?: boolean
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const navigation = useNavigationType()
  // After following a link, the keyboard and the screen reader continue at the new page.
  const arrive = useEffectEvent(() => {
    if (navigation !== NavigationType.Pop) heading.current?.focus({ preventScroll: true })
  })
  useEffect(() => arrive(), [])
  useEffect(() => {
    document.title = `${name} | Paperline`
  }, [name])
  return (
    <header
      className={`flex flex-wrap items-start justify-between gap-x-8 gap-y-4 ${dense ? 'mb-6 xl:mb-4' : 'mb-8'}`}
    >
      <div
        className={`min-w-0 ${dense ? 'xl:flex xl:flex-wrap xl:items-baseline xl:gap-x-7' : 'max-w-[70ch]'}`}
      >
        <h1 ref={heading} tabIndex={-1} className="outline-none wrap-anywhere">
          {title}
        </h1>
        {children && <div className="mt-2.5 text-ink-soft">{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2.5 md:pt-0.5">{actions}</div>}
    </header>
  )
}

export function Loading({ what }: { what: Text }) {
  return (
    <p role="status" className="flex items-center gap-2 py-10 text-ink-soft">
      <LoaderCircle size={18} className="turning" aria-hidden />
      {t('Loading {what}', { what: word(what) })}
    </p>
  )
}

export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  // "Not allowed" and "not found" stay the same, however often somebody tries.
  const final = error instanceof ApiError && [403, 404].includes(error.status)
  return (
    <div
      role="alert"
      className="my-3 flex flex-wrap items-center gap-3 rounded-panel bg-bad-pale px-4 py-3"
    >
      <AlertTriangle size={18} className="shrink-0 text-bad" aria-hidden />
      <p className="min-w-0 flex-1">{messageOf(error)}</p>
      {retry && !final && <Button onClick={retry}>{t('Try again')}</Button>}
    </div>
  )
}

/** Says why there is nothing here and what to do next. */
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="border-y border-rule py-10">
      <p className="text-[1.375rem]">{title}</p>
      {children && <div className="mt-1 max-w-[52ch] text-ink-soft">{children}</div>}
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

/** On a small screen the row can be wider than the page. This moves the chosen part into view. */
export function useChosenInView<Element extends HTMLElement>(chosen: string) {
  const row = useRef<Element>(null)
  useEffect(() => {
    const part = row.current?.querySelector<HTMLElement>('[aria-pressed=true], [aria-current=page]')
    if (row.current && part)
      row.current.scrollLeft = part.offsetLeft - (row.current.clientWidth - part.offsetWidth) / 2
  }, [chosen])
  return row
}

/** One of a few options, for example a filter. */
export function Choice<Value extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: { value: Value; label: ReactNode }[]
  value: Value
  onChange: (value: Value) => void
}) {
  const row = useChosenInView<HTMLDivElement>(value)
  return (
    <div ref={row} role="group" aria-label={label} className="choice">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  )
}

/** Says something important about the page or the step. */
export function Notice({
  tone,
  children,
}: {
  tone: 'bad' | 'person' | 'plain'
  children: ReactNode
}) {
  const color = { bad: 'bg-bad-pale', person: 'bg-person-pale', plain: 'bg-well' }[tone]
  return <div className={`max-w-[80ch] rounded-panel px-4.5 py-3.5 ${color}`}>{children}</div>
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
      <label htmlFor={id} className="mb-1.5 block">
        {label}
        {optional && <span className="font-normal text-ink-soft"> {t('(optional)')}</span>}
      </label>
      {children({
        id,
        'aria-invalid': error ? true : undefined,
        'aria-describedby': notes || undefined,
      })}
      {hint && (
        <p id={`${id}-hint`} className="mt-1.5 text-small text-ink-soft">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="mt-1.5 text-small font-medium text-bad">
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
    const opener = document.activeElement
    dialog?.showModal()
    // The browser would choose the button that closes it.
    dialog
      ?.querySelector<HTMLElement>('form :is(input, select, textarea):not([type=hidden])')
      ?.focus()
    return () => {
      dialog?.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      className={`paper dialog ${wide ? 'max-w-3xl' : 'max-w-lg'}`}
    >
      <div className="flex items-start justify-between gap-4 px-6 pt-5.5">
        <h2 id={id} className="text-[1.625rem] wrap-anywhere">
          {title}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t('Close')}
          className="icon-button -mt-1 -mr-1.5"
        >
          <X size={17} strokeWidth={2.4} aria-hidden />
        </button>
      </div>
      <div className="px-6 pt-4 pb-6">{children}</div>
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
        {t('Show more')}
      </Button>
    </div>
  )
}
