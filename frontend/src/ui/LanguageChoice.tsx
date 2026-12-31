import { LANGUAGES, saveLanguage, t, useLanguage } from '../i18n'
import { Choice } from './kit'

/** Each language is written in itself, so that everybody finds their own. */
const NAMES = { en: 'English', tr: 'Türkçe' }

export function LanguageChoice() {
  return (
    <Choice
      label={t('Language')}
      value={useLanguage()}
      options={LANGUAGES.map((value) => ({
        value,
        label: <span lang={value}>{NAMES[value]}</span>,
      }))}
      onChange={saveLanguage}
    />
  )
}
