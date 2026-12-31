/** Changes of a workflow graph. Every function returns a new graph and leaves the old one alone. */
import { humanise } from '../format'
import { t } from '../i18n'
import type { Case, ExtractField, InputField, Ref, ShownField } from './config'
import { inOrder, isAi, isTrigger, kindOf, portsOf } from './nodeTypes'
import type { Graph, GraphNode } from './nodeTypes'

export type Config = Record<string, unknown>
export interface Draft {
  schema_version: 1
  nodes: GraphNode[]
  edges: NonNullable<Graph['edges']>
}
export type Link = Draft['edges'][number]

const COLUMN = 260
const ROW = 165

export const asDraft = (graph: Graph): Draft => ({
  schema_version: 1,
  nodes: graph.nodes ?? [],
  edges: graph.edges ?? [],
})
export const refTo = (node: string, path: string): Ref => ({ $ref: `nodes.${node}.output.${path}` })
export const isRef = (value: unknown): value is Ref =>
  typeof value === 'object' && value !== null && '$ref' in value
export const linkId = (link: Link) => `${link.source}:${link.port}:${link.target}`

const listOf = <Item>(config: Config | undefined, key: string): Item[] =>
  Array.isArray(config?.[key]) ? (config[key] as Item[]) : []

// ---- What a step produces and what the next steps can use ---------------------------------------

export interface Output {
  path: string
  label: string
  type: string
}

/** The same outputs as in the backend, `domain/node_types.py`. A test compares the two. */
export function outputsOf(node: GraphNode): Output[] {
  const text = (path: string, label: string): Output => ({ path, label, type: 'text' })
  switch (node.type) {
    case 'trigger.manual':
      return listOf<InputField>(node.config, 'fields').map((field) => ({
        path: field.key,
        label: field.label,
        type: field.type ?? 'text',
      }))
    case 'trigger.document':
      return [text('filename', t('File name')), text('sha256', t('Checksum of the file'))]
    case 'document.read':
      return [
        text('text', t('Text of the document')),
        { path: 'pages', label: t('Number of pages'), type: 'decimal' },
        { path: 'characters', label: t('Number of characters'), type: 'decimal' },
      ]
    case 'ai.extract':
      return listOf<ExtractField>(node.config, 'fields').map((field) => ({
        path: field.key,
        label: humanise(field.key),
        type: field.type ?? 'text',
      }))
    case 'ai.classify':
      return [text('label', t('Label')), text('reason', t('Reason of the model'))]
    case 'validate':
      return [
        { path: 'passed', label: t('All checks passed'), type: 'boolean' },
        text('summary', t('Summary of the checks')),
        { path: 'problems', label: t('List of the problems'), type: 'list' },
      ]
    case 'branch':
      return [text('case', t('Chosen case'))]
    case 'approval':
      return [
        ...listOf<ShownField>(node.config, 'fields').map((field) => ({
          path: `values.${field.key}`,
          label: t('{name} (approved)', { name: field.label }),
          type: 'any',
        })),
        text('decision', t('Decision')),
        text('decided_by', t('Decided by')),
        text('comment', t('Comment')),
      ]
    case 'record.save':
      return [text('record_id', t('ID of the record'))]
    case 'webhook.send':
      return [{ path: 'status_code', label: t('Status of the answer'), type: 'decimal' }]
    default:
      return []
  }
}

function reachable(links: Link[], start: string, from: 'source' | 'target'): Set<string> {
  const to = from === 'source' ? 'target' : 'source'
  const seen = new Set<string>()
  const queue = [start]
  for (let id = queue.pop(); id !== undefined; id = queue.pop())
    for (const link of links)
      if (link[from] === id && !seen.has(link[to])) {
        seen.add(link[to])
        queue.push(link[to])
      }
  return seen
}

/** The steps that run before a step. Only their values can be used in it. */
export function stepsBefore(graph: Draft, id: string): GraphNode[] {
  const before = reachable(graph.edges, id, 'target')
  return inOrder(graph).filter((node) => before.has(node.id) && node.id !== id)
}

export function canConnect(graph: Draft, source: string, port: string, target: string): boolean {
  const type = graph.nodes.find((node) => node.id === target)?.type
  return (
    source !== target &&
    type !== undefined &&
    !isTrigger(type) &&
    !graph.edges.some((l) => l.source === source && l.port === port && l.target === target) &&
    // A way back from the target to the source would be a loop.
    !reachable(graph.edges, target, 'source').has(source)
  )
}

// ---- Changes ------------------------------------------------------------------------------------

export const connect = (graph: Draft, source: string, port: string, target: string): Draft =>
  canConnect(graph, source, port, target)
    ? { ...graph, edges: [...graph.edges, { source, port, target }] }
    : graph

export const disconnect = (graph: Draft, ids: string[]): Draft => ({
  ...graph,
  edges: graph.edges.filter((link) => !ids.includes(linkId(link))),
})

export const updateStep = (graph: Draft, id: string, change: Partial<GraphNode>): Draft => ({
  ...graph,
  nodes: graph.nodes.map((node) => (node.id === id ? { ...node, ...change } : node)),
})

export const removeSteps = (graph: Draft, ids: string[]): Draft => ({
  ...graph,
  nodes: graph.nodes.filter((node) => !ids.includes(node.id)),
  edges: graph.edges.filter((link) => !ids.includes(link.source) && !ids.includes(link.target)),
})

/** Replaces references everywhere, so that renaming a field does not break the steps after it. */
export function renameOutput(graph: Draft, id: string, from: string, to: string): Draft {
  if (from === to || !from) return graph
  const [before, after] = [refTo(id, from).$ref, refTo(id, to).$ref]
  const replace = (value: unknown): unknown => {
    if (isRef(value)) return value.$ref === before ? { $ref: after } : value
    if (Array.isArray(value)) return value.map(replace)
    if (typeof value === 'object' && value !== null)
      return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, replace(item)]))
    return value
  }
  return {
    ...graph,
    nodes: graph.nodes.map((node) => ({ ...node, config: replace(node.config) as Config })),
  }
}

/** Removing a case of a branch also removes the way that started there. */
export const removePort = (graph: Draft, id: string, port: string): Draft => ({
  ...graph,
  edges: graph.edges.filter((link) => !(link.source === id && link.port === port)),
})

/** "Net amount (EUR)" becomes "net_amount_eur". Never the same as one of the names in `taken`. */
export function slug(text: string, taken: string[] = [], fallback = 'field'): string {
  const plain = text
    .normalize('NFKD')
    .toLowerCase()
    // The dots and hooks of "ü" and "ş" are characters of their own now. "ı" has none.
    .replace(/\p{M}/gu, '')
    .replaceAll('ı', 'i')
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^[^a-z]+|_+$/g, '')
    .slice(0, 36)
  const base = plain || fallback
  let result = base
  for (let number = 2; taken.includes(result); number++) result = `${base}_${number}`
  return result
}

/** Places the steps in rows from top to bottom, in the order in which they run. */
export function tidy(graph: Draft): Draft {
  const level = new Map<string, number>()
  for (const node of inOrder(graph)) {
    const before = graph.edges.filter((link) => link.target === node.id)
    level.set(node.id, Math.max(0, ...before.map((link) => (level.get(link.source) ?? -1) + 1)))
  }
  // Steps in the same row stand in the order of the outputs that lead to them from right above.
  const linksTo = (id: string) =>
    graph.edges
      .filter((item) => item.target === id)
      .sort((a, b) => (level.get(b.source) ?? 0) - (level.get(a.source) ?? 0))
  const rank = (id: string) => {
    const [link] = linksTo(id)
    const source = link && graph.nodes.find((node) => node.id === link.source)
    return source ? portsOf(source).indexOf(link.port) : 0
  }
  const rows = Map.groupBy(inOrder(graph), (node) => level.get(node.id) ?? 0)
  const place = new Map<string, { x: number; y: number }>()
  for (const [row, nodes] of rows)
    nodes
      .sort((a, b) => rank(a.id) - rank(b.id))
      .forEach((node, index) => {
        // A step that is alone in its row stands below the step that leads to it.
        const above = place.get(linksTo(node.id)[0]?.source ?? '')
        const joins = linksTo(node.id).length > 1
        const middle = nodes.length === 1 && above && !joins ? above.x : 0
        place.set(node.id, { x: middle + (index - (nodes.length - 1) / 2) * COLUMN, y: row * ROW })
      })
  return {
    ...graph,
    nodes: graph.nodes.map((node) => ({ ...node, position: place.get(node.id) ?? { x: 0, y: 0 } })),
  }
}

/**
 * Adds a step. After a selected step it is connected to the first free output, and its settings
 * start with the values that are most likely wanted.
 */
export function addStep(
  graph: Draft,
  type: string,
  after?: string,
  position?: { x: number; y: number },
): { graph: Draft; id: string } {
  const id = slug(
    type.replace(/^.*\./, ''),
    graph.nodes.map((node) => node.id),
    'step',
  )
  const previous = isTrigger(type) ? undefined : graph.nodes.find((node) => node.id === after)
  const port =
    previous &&
    (portsOf(previous).find(
      (item) => !graph.edges.some((link) => link.source === previous.id && link.port === item),
    ) ??
      portsOf(previous)[0])
  const node: GraphNode = {
    id,
    type,
    name: kindOf(type).title,
    config: {},
    position: position ?? freePlace(graph, previous),
  }
  let next: Draft = { ...graph, nodes: [...graph.nodes, node] }
  if (previous && port) next = connect(next, previous.id, port, id)
  return { graph: updateStep(next, id, { config: firstSettings(type, next, id) }), id }
}

function freePlace(graph: Draft, previous: GraphNode | undefined) {
  const bottom = Math.max(-ROW, ...graph.nodes.map((node) => node.position?.y ?? 0))
  const wanted = previous
    ? { x: previous.position?.x ?? 0, y: (previous.position?.y ?? 0) + ROW }
    : { x: 0, y: bottom + ROW }
  const isTaken = () =>
    graph.nodes.some(
      (node) =>
        Math.abs((node.position?.x ?? 0) - wanted.x) < COLUMN * 0.8 &&
        Math.abs((node.position?.y ?? 0) - wanted.y) < ROW * 0.8,
    )
  while (isTaken()) wanted.x += COLUMN
  return wanted
}

/** The last step before this one that fulfils the condition. */
const nearest = (steps: GraphNode[], test: (node: GraphNode) => boolean) => steps.findLast(test)

export function firstSettings(type: string, graph: Draft, id: string): Config {
  const before = stepsBefore(graph, id)
  const reader = nearest(before, (node) => node.type === 'document.read')
  const start = nearest(before, (node) => node.type === 'trigger.manual')
  const message = start && outputsOf(start).find((output) => output.type === 'text')
  const source = reader
    ? refTo(reader.id, 'text')
    : start && message
      ? refTo(start.id, message.path)
      : { $ref: '' }
  const proposal = nearest(before, (node) => isAi(node.type))
  const approval = nearest(before, (node) => node.type === 'approval')
  const values = (node: GraphNode | undefined, prefix = '') =>
    (node ? outputsOf(node) : [])
      .filter((output) => output.path.startsWith(prefix))
      .map((output) => ({ ...output, key: output.path.slice(prefix.length) }))

  switch (type) {
    case 'trigger.manual':
      return { fields: [{ key: 'message', label: t('Message'), type: 'text', multiline: true }] }
    case 'ai.extract':
      return { source, instructions: '', fields: [{ key: 'title', description: '', type: 'text' }] }
    case 'ai.classify':
      return {
        source,
        instructions: '',
        labels: [
          { name: 'first', description: '' },
          { name: 'second', description: '' },
        ],
      }
    case 'validate': {
      const first = values(proposal)[0]
      const field = proposal && first ? refTo(proposal.id, first.path) : { $ref: '' }
      return { rules: [{ kind: 'required', field, message: '' }] }
    }
    case 'branch': {
      const field = proposal ? refTo(proposal.id, outputsOf(proposal)[0]?.path ?? '') : { $ref: '' }
      const conditions = [{ field, operator: 'equals', value: '' }]
      return { cases: [{ name: 'case_1', label: t('First case'), match: 'all', conditions }] }
    }
    case 'approval': {
      const shown = values(proposal ?? start)
      const from = (proposal ?? start)?.id ?? ''
      return {
        instructions: '',
        allow_self_approval: false,
        fields: shown.map((output) => ({
          key: output.key,
          label: output.label,
          value: refTo(from, output.path),
        })),
      }
    }
    case 'record.save':
    case 'webhook.send': {
      const data = Object.fromEntries(
        (approval ? values(approval, 'values.') : values(proposal)).map((output) => [
          output.key,
          refTo((approval ?? proposal)?.id ?? '', output.path),
        ]),
      )
      return type === 'record.save'
        ? { collection: 'records', data }
        : { destination_id: '', data: approval ? data : {} }
    }
    default:
      return {}
  }
}

export const casesOf = (node: GraphNode) => listOf<Case>(node.config, 'cases')
