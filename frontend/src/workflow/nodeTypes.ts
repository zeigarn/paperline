import {
  FileInput,
  FileText,
  GitBranch,
  Highlighter,
  ListChecks,
  MousePointerClick,
  Save,
  Send,
  Tags,
  UserRoundPen,
  CircleHelp,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { Schemas } from '../api/client'
import type { Case } from './config'

export type Graph = Schemas['Graph']
export type GraphNode = Schemas['Node']

export interface NodeKind {
  title: string
  icon: LucideIcon
  /** Who acts in this step. */
  actor: string
  description: string
}

export const NODE_KINDS: Record<string, NodeKind> = {
  'trigger.manual': {
    title: 'Manual start',
    icon: MousePointerClick,
    actor: 'Start',
    description: 'Somebody fills in a form.',
  },
  'trigger.document': {
    title: 'Document upload',
    icon: FileInput,
    actor: 'Start',
    description: 'Starts with a PDF or text file.',
  },
  'document.read': {
    title: 'Read document',
    icon: FileText,
    actor: 'Document',
    description: 'Gets the text of the uploaded file.',
  },
  'ai.extract': {
    title: 'Extract fields',
    icon: Highlighter,
    actor: 'AI proposal',
    description: 'A model proposes a value for each field.',
  },
  'ai.classify': {
    title: 'Classify',
    icon: Tags,
    actor: 'AI proposal',
    description: 'A model proposes one label from your list.',
  },
  validate: {
    title: 'Check rules',
    icon: ListChecks,
    actor: 'Rule',
    description: 'Checks values with fixed rules, without AI.',
  },
  branch: {
    title: 'Branch',
    icon: GitBranch,
    actor: 'Rule',
    description: 'Continues with the first case that matches.',
  },
  approval: {
    title: 'Approval',
    icon: UserRoundPen,
    actor: 'Person',
    description: 'Waits until a person approves or rejects.',
  },
  'record.save': {
    title: 'Save record',
    icon: Save,
    actor: 'Action',
    description: 'Saves values in a collection.',
  },
  'webhook.send': {
    title: 'Send webhook',
    icon: Send,
    actor: 'Action',
    description: 'Sends values to another system, those of a model only after an approval.',
  },
}

const UNKNOWN: NodeKind = { title: 'Unknown step', icon: CircleHelp, actor: '', description: '' }

export const kindOf = (type: string): NodeKind => NODE_KINDS[type] ?? UNKNOWN
export const isAi = (type: string) => type.startsWith('ai.')
export const isTrigger = (type: string) => type.startsWith('trigger.')

const PORT_LABELS: Record<string, string> = {
  out: 'Next',
  unresolved: 'No usable answer',
  valid: 'All checks pass',
  invalid: 'A check fails',
  approved: 'Approved',
  rejected: 'Rejected',
  else: 'Otherwise',
}

function casesOf(node: Pick<GraphNode, 'config'>): Case[] {
  const cases = node.config?.cases
  return Array.isArray(cases) ? (cases as Case[]) : []
}

/** The outputs of a step, in the order in which they are shown. */
export function portsOf(node: Pick<GraphNode, 'type' | 'config'>): string[] {
  switch (node.type) {
    case 'ai.extract':
    case 'ai.classify':
      return ['out', 'unresolved']
    case 'validate':
      return ['valid', 'invalid']
    case 'approval':
      return ['approved', 'rejected']
    case 'branch':
      return [...casesOf(node).map((item) => item.name), 'else']
    default:
      return ['out']
  }
}

export function portLabel(node: Pick<GraphNode, 'config'>, port: string): string {
  const named = casesOf(node).find((item) => item.name === port)
  return named?.label ?? PORT_LABELS[port] ?? port
}

/** Steps in the order in which they can run, for lists. Works for incomplete graphs too. */
export function inOrder(graph: Graph): GraphNode[] {
  const nodes = graph.nodes ?? []
  const level = new Map(nodes.map((node) => [node.id, 0]))
  // Longest path by repeated relaxation. The limit ends the loop if there is a cycle.
  for (let round = 0; round < nodes.length; round++) {
    let changed = false
    for (const edge of graph.edges ?? []) {
      const next = (level.get(edge.source) ?? 0) + 1
      if (level.has(edge.target) && next > (level.get(edge.target) ?? 0) && next <= nodes.length) {
        level.set(edge.target, next)
        changed = true
      }
    }
    if (!changed) break
  }
  return [...nodes].sort(
    (a, b) =>
      (level.get(a.id) ?? 0) - (level.get(b.id) ?? 0) ||
      (a.position?.y ?? 0) - (b.position?.y ?? 0),
  )
}
