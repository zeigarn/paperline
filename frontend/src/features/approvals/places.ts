/** A part of the text of a document in which a value stands. */
export interface Place {
  key: string
  from: number
  to: number
}

/** In the languages of the sample documents. */
const MONTHS = [
  'January February March April May June July August September October November December',
  'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre',
  'Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık',
].map((names) => names.split(' '))

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** 2056.31 is written 2,056.31 or 2.056,31 or 2 056.31 in a document. */
function numberPattern(text: string): string {
  const [whole = '', part = ''] = text.replace('-', '').split('.')
  const groups = whole.replace(/\B(?=(\d{3})+$)/g, "[.,' \\u00a0]?")
  const zeros = part.length < 2 ? '0'.repeat(2 - part.length) : ''
  if (part === '') return `${groups}(?:[.,]00)?`
  return `${groups}[.,]${part}(?:${zeros})?`
}

/** 2026-11-12 is written 12 November 2026, November 12, 2026, 12.11.2026 or 12/11/2026. */
function datePattern(year: string, month: string, day: string): string {
  const names = MONTHS.map((language) => language[Number(month) - 1] ?? '')
  const word = `(?:${names.join('|')}|(?:${names.map((name) => name.slice(0, 3)).join('|')})\\.?)`
  const d = `0?${Number(day)}`
  const m = `0?${Number(month)}`
  return [
    `${year}-${month}-${day}`,
    `${d}\\.? ${word},? ${year}`,
    `${word} ${d},? ${year}`,
    `${d}[./-]${m}[./-]${year}`,
  ].join('|')
}

function patternOf(value: unknown): string | null {
  if (typeof value === 'number') return numberPattern(String(value))
  if (typeof value !== 'string' || value.trim().length < 2) return null
  const text = value.trim()
  const date = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text)
  if (date) return datePattern(date[1] ?? '', date[2] ?? '', date[3] ?? '')
  if (/^-?\d+(\.\d+)?$/.test(text)) return `${numberPattern(text)}|${escape(text)}`
  // A line break in the document can stand where the value has a space.
  return text.split(/\s+/).map(escape).join('\\s+')
}

/**
 * Where the values stand in the text, in the order of the text and without overlaps. This only finds
 * the same characters again. It does not say where a model looked, and not that a value is right.
 */
export function placesOf(text: string, values: { key: string; value: unknown }[]): Place[] {
  const found: Place[] = []
  for (const { key, value } of values) {
    const pattern = patternOf(value)
    if (pattern === null) continue
    // Not inside a longer word or number.
    const search = new RegExp(
      `(?<![\\p{L}\\d]|\\d[.,])(?:${pattern})(?![\\p{L}\\d]|[.,]\\d)`,
      'giu',
    )
    for (const match of text.matchAll(search))
      found.push({ key, from: match.index, to: match.index + match[0].length })
  }
  // Of two that overlap, the longer one is the more exact.
  found.sort((a, b) => b.to - b.from - (a.to - a.from))
  const kept: Place[] = []
  for (const place of found)
    if (!kept.some((other) => place.from < other.to && other.from < place.to)) kept.push(place)
  return kept.sort((a, b) => a.from - b.from)
}
