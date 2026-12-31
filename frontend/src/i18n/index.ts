/**
 * The interface in English and Turkish, without a library. The English text itself is the name of an
 * entry, so the pages can be read as before, and a text without a Turkish entry is a type error.
 */
import { Fragment, createElement, useSyncExternalStore } from 'react'
import type { ReactNode } from 'react'
import { tr } from './tr'

export const LANGUAGES = ['en', 'tr'] as const
export type Language = (typeof LANGUAGES)[number]

/** After "@" stands what the text means there, if Turkish needs two words. It is never shown. */
export type Text = keyof typeof tr

type Names<Entry> = Entry extends `${string}{${infer Name}}${infer Rest}`
  ? Name | Names<Rest>
  : never
type Values<Entry, Value> = [Names<Entry>] extends [never] ? [] : [Record<Names<Entry>, Value>]

const KEY = 'paperline.language'
const LOCALES = { en: 'en-GB', tr: 'tr-TR' } as const

let current: Language = 'en'
const listeners = new Set<() => void>()

export const language = () => current
/** For dates and numbers. */
export const locale = () => LOCALES[current]

/** The choice of this browser. Without one, the first language of the browser that is known here. */
export function readLanguage(): Language {
  const find = (tag: string | null) => LANGUAGES.find((item) => tag?.toLowerCase().startsWith(item))
  try {
    const saved = find(localStorage.getItem(KEY))
    if (saved) return saved
  } catch {
    // The storage can be switched off.
  }
  return navigator.languages.map(find).find(Boolean) ?? 'en'
}

export function applyLanguage(value: Language): void {
  current = value
  document.documentElement.lang = value
  for (const listener of listeners) listener()
}

export function saveLanguage(value: Language): void {
  applyLanguage(value)
  try {
    localStorage.setItem(KEY, value)
  } catch {
    // It stays until the page is closed.
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Draws a component again when the language changes. The one at the top is enough for all pages. */
export const useLanguage = () => useSyncExternalStore(subscribe, language)

/** A text from a table. It has no gaps that have to be filled. */
export const word = (text: Text): string =>
  current === 'tr' ? tr[text] : text.replace(/@\w+$/, '')

export function t<Entry extends Text>(
  text: Entry,
  ...[values]: Values<Entry, string | number>
): string {
  const all = values as Record<string, string | number> | undefined
  return word(text).replace(/\{(\w+)\}/g, (_, name: string) => String(all?.[name] ?? ''))
}

/** In Turkish "1.250" is more than a thousand, but here it is 1.25. English needs no such note. */
export const numberHint = (): string | undefined =>
  current === 'tr' ? 'Ondalık için nokta kullanın, binlik ayırıcı yazmayın: 1250.50' : undefined

/** The same for a sentence with a link, a time or something else that is more than text in it. */
export function rich<Entry extends Text>(
  text: Entry,
  ...[values]: Values<Entry, ReactNode>
): ReactNode {
  const all = values as Record<string, ReactNode> | undefined
  const parts = word(text).split(/\{(\w+)\}/)
  return createElement(
    Fragment,
    null,
    ...parts.map((part, index) => (index % 2 === 1 ? all?.[part] : part)),
  )
}

/** All labels of a list of options. */
export const each = <Option extends string>(texts: Record<Option, Text>): Record<Option, string> =>
  Object.fromEntries(
    Object.entries<Text>(texts).map(([option, text]) => [option, word(text)]),
  ) as Record<Option, string>

/** In Turkish the small letter of "I" is "ı". */
export const lower = (text: string) => text.toLocaleLowerCase(locale())
export const upper = (text: string) => text.toLocaleUpperCase(locale())
