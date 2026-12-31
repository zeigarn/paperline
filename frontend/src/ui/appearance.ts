export const APPEARANCES = ['system', 'light', 'dark'] as const
export type Appearance = (typeof APPEARANCES)[number]

const KEY = 'paperline.appearance'

/** The choice of this browser. The storage can be switched off, then the system decides. */
export function readAppearance(): Appearance {
  try {
    return APPEARANCES.find((item) => item === localStorage.getItem(KEY)) ?? 'system'
  } catch {
    return 'system'
  }
}

export function applyAppearance(value: Appearance): void {
  const { dataset } = document.documentElement
  if (value === 'system') delete dataset.appearance
  else dataset.appearance = value
}

export function saveAppearance(value: Appearance): void {
  applyAppearance(value)
  try {
    localStorage.setItem(KEY, value)
  } catch {
    // It stays until the page is closed.
  }
}
