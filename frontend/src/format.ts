import { language, locale, t, upper, word } from './i18n'
import type { Text } from './i18n'
import { fieldName } from './i18n/server'

/** Makes one formatter for each language, when it is needed. */
function formatter(options: Intl.DateTimeFormatOptions) {
  const made = new Map<string, Intl.DateTimeFormat>()
  return {
    format(date: Date) {
      const found = made.get(locale()) ?? new Intl.DateTimeFormat(locale(), options)
      made.set(locale(), found)
      return found.format(date)
    },
  }
}

const dateTime = formatter({
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})
const full = formatter({ dateStyle: 'full', timeStyle: 'long' })
const clock = formatter({ timeStyle: 'medium' })
const day = formatter({ day: 'numeric', month: 'short' })

export const formatDateTime = (value: string) => dateTime.format(new Date(value))
export const formatFull = (value: string) => full.format(new Date(value))
export const formatClock = (value: string) => clock.format(new Date(value))
export const formatDay = (value: string) => day.format(new Date(value))

const longDay = formatter({
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
})
export const formatLongDay = (value: string) => longDay.format(new Date(value))
const weekday = formatter({ weekday: 'short' })
export const formatWeekday = (value: string) => weekday.format(new Date(value))

const date = formatter({ day: 'numeric', month: 'long', year: 'numeric' })
export const formatDate = (value: string) => date.format(new Date(value))

export const formatNumber = (value: number) => value.toLocaleString(locale())
/** With a fixed number of digits after the point, or after the comma in Turkish. */
const fixed = (value: number, digits: number) =>
  value.toLocaleString(locale(), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  })
export const formatAmount = (value: number) =>
  value.toLocaleString(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function formatDuration(milliseconds: number): string {
  const seconds = Math.max(0, milliseconds) / 1000
  if (seconds < 1) return t('{ms} ms', { ms: Math.round(seconds * 1000) })
  if (seconds < 60) return t('{s} s', { s: fixed(seconds, 1) })
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return t('{min} min {s} s', { min: minutes, s: Math.floor(seconds % 60) })
  const hours = Math.floor(minutes / 60)
  if (hours < 48) return t('{h} h {min} min', { h: hours, min: minutes % 60 })
  return t('{days} days {h} h', { days: Math.floor(hours / 24), h: hours % 24 })
}

export function durationBetween(start: string | null, end: string | null): string | null {
  if (!start) return null
  return formatDuration((end ? Date.parse(end) : Date.now()) - Date.parse(start))
}

export function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${fixed(bytes / 1024 / 1024, 1)} MB`
}

/** In Turkish the word after a number has no plural. */
export const count = (number: number, one: Text, many = `${one}s`) =>
  `${formatNumber(number)} ${number === 1 || language() === 'tr' ? word(one) : many}`

/** "a, b and c" */
export const joinWords = (words: string[]) =>
  words.length < 2
    ? (words[0] ?? '')
    : t('{words} and {last}', { words: words.slice(0, -1).join(', '), last: words.at(-1) ?? '' })

const ENGLISH_I = /^(in|index|info|input|insurance|interest|invoice|is|issue|item|items)\b/

/** "invoice_number" becomes "Invoice number", "vat_id" becomes "VAT ID". */
export function humanise(key: string): string {
  const known = fieldName(key)
  if (known) return known
  const text = key
    .replaceAll('_', ' ')
    .replace(/\b(id|vat|iban|url|pdf)\b/gi, (word) => word.toUpperCase())
    .trim()
  // "invoice_total" has no dotted capital, "iptal_nedeni" has one.
  const first = ENGLISH_I.test(text) ? text.charAt(0).toUpperCase() : upper(text.charAt(0))
  return first + text.slice(1)
}
