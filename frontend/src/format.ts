const dateTime = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})
const full = new Intl.DateTimeFormat('en-GB', { dateStyle: 'full', timeStyle: 'long' })
const clock = new Intl.DateTimeFormat('en-GB', { timeStyle: 'medium' })
const day = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' })

export const formatDateTime = (value: string) => dateTime.format(new Date(value))
export const formatFull = (value: string) => full.format(new Date(value))
export const formatClock = (value: string) => clock.format(new Date(value))
export const formatDay = (value: string) => day.format(new Date(value))

const longDay = new Intl.DateTimeFormat('en-GB', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
})
export const formatLongDay = (value: string) => longDay.format(new Date(value))
const weekday = new Intl.DateTimeFormat('en-GB', { weekday: 'short' })
export const formatWeekday = (value: string) => weekday.format(new Date(value))

export function formatDuration(milliseconds: number): string {
  const seconds = Math.max(0, milliseconds) / 1000
  if (seconds < 1) return `${Math.round(seconds * 1000)} ms`
  if (seconds < 60) return `${seconds.toFixed(1)} s`
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} min ${Math.floor(seconds % 60)} s`
  const hours = Math.floor(minutes / 60)
  if (hours < 48) return `${hours} h ${minutes % 60} min`
  return `${Math.floor(hours / 24)} days ${hours % 24} h`
}

export function durationBetween(start: string | null, end: string | null): string | null {
  if (!start) return null
  return formatDuration((end ? Date.parse(end) : Date.now()) - Date.parse(start))
}

export function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export const count = (number: number, one: string, many = `${one}s`) =>
  `${number.toLocaleString('en-GB')} ${number === 1 ? one : many}`

/** "invoice_number" becomes "Invoice number", "vat_id" becomes "VAT ID". */
export function humanise(key: string): string {
  const text = key
    .replaceAll('_', ' ')
    .replace(/\b(id|vat|iban|url|pdf)\b/gi, (word) => word.toUpperCase())
    .trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}
