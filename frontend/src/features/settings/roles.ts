import type { Schemas } from '../../api/client'

export type Role = Schemas['UserCreate']['roles'][number]

/** No role contains another one. A person can have several. */
export const ROLES: Record<string, { label: string; can: string } | undefined> = {
  operator: {
    label: 'Operator',
    can: 'Starts workflows, edits drafts and reads records.',
  },
  approver: {
    label: 'Approver',
    can: 'Decides about the values that a workflow asks for.',
  },
  administrator: {
    label: 'Administrator',
    can: 'Publishes workflows, manages people and destinations and reads the activity.',
  },
}

export const ALL_ROLES = ['operator', 'approver', 'administrator'] as const satisfies Role[]
