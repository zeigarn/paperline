import type { Schemas } from '../../api/client'
import { t } from '../../i18n'

export type Role = Schemas['UserCreate']['roles'][number]

/** No role contains another one. A person can have several. Read again after a change of language. */
export const ROLES: Record<string, { label: string; can: string } | undefined> = {
  operator: {
    get label() {
      return t('Operator')
    },
    get can() {
      return t('Starts workflows, edits drafts and reads records.')
    },
  },
  approver: {
    get label() {
      return t('Approver')
    },
    get can() {
      return t('Decides about the values that a workflow asks for.')
    },
  },
  administrator: {
    get label() {
      return t('Administrator')
    },
    get can() {
      return t('Publishes workflows, manages people and destinations and reads the activity.')
    },
  },
}

export const ALL_ROLES = ['operator', 'approver', 'administrator'] as const satisfies Role[]
