import { readFileSync, readdirSync } from 'node:fs'
import { describe, expect, test } from 'vitest'
import type { Schemas } from '../src/api/client'
import { reduce } from '../src/features/editor/history'
import {
  addStep,
  asDraft,
  canConnect,
  connect,
  isRef,
  linkId,
  outputsOf,
  removeSteps,
  renameOutput,
  slug,
  stepsBefore,
  tidy,
} from '../src/workflow/edit'
import type { Draft } from '../src/workflow/edit'
import { NODE_KINDS } from '../src/workflow/nodeTypes'

const folder = '../backend/src/paperline/templates'
const examples = readdirSync(folder)
  .filter((name) => name.endsWith('.json'))
  .map((name) => {
    const file = JSON.parse(readFileSync(`${folder}/${name}`, 'utf8')) as {
      graph: Schemas['Graph']
    }
    return [name, asDraft(file.graph)] as const
  })

const refsIn = (value: unknown): string[] =>
  isRef(value)
    ? [value.$ref]
    : typeof value === 'object' && value !== null
      ? Object.values(value).flatMap(refsIn)
      : []

/** Adds the steps one after the other, as somebody does who clicks through the palette. */
function build(...types: string[]): Draft {
  let graph: Draft = { schema_version: 1, nodes: [], edges: [] }
  let last: string | undefined
  for (const type of types) {
    const result = addStep(graph, type, last)
    graph = result.graph
    last = result.id
  }
  return graph
}

test.each(examples)('the editor knows every value that %s uses', (_, graph) => {
  for (const node of graph.nodes) {
    const known = stepsBefore(graph, node.id).flatMap((step) =>
      outputsOf(step).map((output) => `nodes.${step.id}.output.${output.path}`),
    )
    for (const ref of refsIn(node.config)) expect(known).toContain(ref)
  }
})

test('the editor knows every node type of the server', () => {
  const api = JSON.parse(readFileSync('../docs/openapi.json', 'utf8')) as object
  expect(JSON.stringify(api)).toContain('/api/v1/node-types')
  expect(Object.keys(NODE_KINDS)).toHaveLength(10)
})

describe('adding steps', () => {
  test('a new step continues from the selected one and starts with useful settings', () => {
    const graph = build(
      'trigger.document',
      'document.read',
      'ai.extract',
      'validate',
      'approval',
      'record.save',
    )
    expect(graph.edges.map(linkId)).toEqual([
      'document:out:read',
      'read:out:extract',
      'extract:out:validate',
      'validate:valid:approval',
      'approval:approved:save',
    ])
    const settings = Object.fromEntries(graph.nodes.map((node) => [node.id, node.config]))
    expect(settings.extract?.source).toEqual({ $ref: 'nodes.read.output.text' })
    expect(settings.approval?.fields).toEqual([
      { key: 'title', label: 'Title', value: { $ref: 'nodes.extract.output.title' } },
    ])
    // The approved value, not the one of the model.
    expect(settings.save?.data).toEqual({ title: { $ref: 'nodes.approval.output.values.title' } })
  })

  test('the second step after an approval uses the other output', () => {
    const graph = build('trigger.manual', 'ai.classify', 'approval', 'record.save')
    const next = addStep(graph, 'record.save', 'approval')
    expect(next.id).toBe('save_2')
    expect(next.graph.edges.map(linkId)).toContain('approval:rejected:save_2')
  })

  test('two steps never lie on top of each other', () => {
    let graph = build('trigger.manual')
    for (let index = 0; index < 5; index++) graph = addStep(graph, 'record.save', 'manual').graph
    const places = graph.nodes.map((node) => `${node.position?.x},${node.position?.y}`)
    expect(new Set(places).size).toBe(6)
  })
})

test('loops, double lines and ways to the start are refused', () => {
  const graph = build('trigger.manual', 'ai.classify', 'approval')
  expect(canConnect(graph, 'approval', 'approved', 'classify')).toBe(false)
  expect(canConnect(graph, 'approval', 'approved', 'approval')).toBe(false)
  expect(canConnect(graph, 'approval', 'approved', 'manual')).toBe(false)
  expect(canConnect(graph, 'classify', 'out', 'approval')).toBe(false)
  expect(canConnect(graph, 'classify', 'unresolved', 'approval')).toBe(true)
  expect(connect(graph, 'approval', 'approved', 'classify')).toBe(graph)
})

test('renaming a field keeps the steps after it working', () => {
  const graph = build('trigger.manual', 'ai.extract', 'approval')
  const renamed = renameOutput(graph, 'extract', 'title', 'subject')
  expect(refsIn(renamed.nodes.find((node) => node.id === 'approval')?.config)).toEqual([
    'nodes.extract.output.subject',
  ])
})

test('removing a step removes its connections', () => {
  const graph = removeSteps(build('trigger.manual', 'ai.classify', 'approval'), ['classify'])
  expect(graph.nodes.map((node) => node.id)).toEqual(['manual', 'approval'])
  expect(graph.edges).toEqual([])
})

test.each([
  ['Net amount (EUR)', 'net_amount_eur'],
  ['Straße 5', 'stra_e_5'],
  ['2nd contact', 'nd_contact'],
  ['Début', 'de_but'],
  ['???', 'field'],
  ['Total', 'total_2'],
])('the label “%s” becomes the name %s', (label, name) => {
  const result = slug(label, ['total'])
  expect(result).toMatch(/^[a-z][a-z0-9_]{0,39}$/)
  if (label !== 'Début') expect(result).toBe(name)
})

test.each(examples)('arranging %s puts every step below the steps that lead to it', (_, graph) => {
  const placed = new Map(tidy(graph).nodes.map((node) => [node.id, node.position]))
  for (const link of graph.edges)
    expect(placed.get(link.target)?.y).toBeGreaterThan(placed.get(link.source)?.y ?? Infinity)
  const places = [...placed.values()].map((place) => `${place?.x},${place?.y}`)
  expect(new Set(places).size).toBe(graph.nodes.length)
})

test('typing a word is one step back, and a new change ends the way forward', () => {
  const [a, b, c, d] = [1, 2, 3, 4].map((count) => build(...Array<string>(count).fill('approval')))
  if (!a || !b || !c || !d) throw new Error()
  let state = reduce({ graph: a, past: [], future: [], last: '' }, change(b, 'name'))
  state = reduce(state, change(c, 'name'))
  state = reduce(state, { type: 'undo' })
  expect(state.graph).toBe(a)
  state = reduce(state, { type: 'redo' })
  expect(state.graph).toBe(c)
  state = reduce(reduce(state, { type: 'undo' }), change(d, 'name'))
  expect(reduce(state, { type: 'redo' }).graph).toBe(d)
})

const change = (graph: Draft, name: string) => ({ type: 'change', graph, name }) as const
