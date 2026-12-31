import '@xyflow/react/dist/base.css'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  useNodesInitialized,
  useReactFlow,
} from '@xyflow/react'
import type { Edge, EdgeChangeset, Node, NodeChangeset, NodeProps } from '@xyflow/react'
import { TriangleAlert } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { t } from '../../i18n'
import { canConnect, connect, disconnect, linkId, removeSteps } from '../../workflow/edit'
import type { Draft } from '../../workflow/edit'
import { isTrigger, kindOf, portLabel, portsOf } from '../../workflow/nodeTypes'
import type { GraphNode } from '../../workflow/nodeTypes'
import { KindIcon } from '../../workflow/KindIcon'
import { STEP_TYPE } from './Palette'

type StepNode = Node<{ step: GraphNode; problem: 'error' | 'warning' | undefined }, 'step'>

const NODE_TYPES = { step: Step }
const FIT = { maxZoom: 1, padding: { x: '28px', bottom: '28px', top: '72px' } } as const
const ARROW = {
  type: MarkerType.ArrowClosed,
  width: 18,
  height: 18,
  color: 'var(--color-rule-strong)',
}

interface Props {
  graph: Draft
  selected: string | undefined
  problems: Map<string, 'error' | 'warning'>
  select: (id: string | undefined) => void
  change: (graph: Draft, name?: string) => void
  add: (type: string, position: { x: number; y: number }) => void
}

/** The picture of the workflow. Everything it can do is also possible in the settings and the list. */
export function Canvas({ graph, selected, problems, select, change, add }: Props) {
  // Sizes come from the browser and positions change while somebody drags. Neither is saved.
  const [sizes, setSizes] = useState<Record<string, { width: number; height: number }>>({})
  const [moving, setMoving] = useState<Record<string, { x: number; y: number }>>({})
  const [links, setLinks] = useState<string[]>([])
  const { screenToFlowPosition, fitView } = useReactFlow()
  // The sizes of the steps are known only after the first drawing.
  const ready = useNodesInitialized()
  useEffect(() => {
    if (ready) void fitView(FIT)
  }, [ready, fitView])

  const nodes = useMemo<StepNode[]>(
    () =>
      graph.nodes.map((step) => ({
        id: step.id,
        type: 'step',
        position: moving[step.id] ?? { x: step.position?.x ?? 0, y: step.position?.y ?? 0 },
        measured: sizes[step.id],
        selected: step.id === selected,
        ariaLabel: `${step.name}, ${kindOf(step.type).title}`,
        data: { step, problem: problems.get(step.id) },
      })),
    [graph.nodes, moving, sizes, selected, problems],
  )
  const edges = useMemo<Edge[]>(() => {
    const names = new Map(graph.nodes.map((node) => [node.id, node.name]))
    return graph.edges.map((link) => ({
      id: linkId(link),
      source: link.source,
      sourceHandle: link.port,
      target: link.target,
      selected: links.includes(linkId(link)),
      markerEnd: ARROW,
      ariaLabel: t('Connection from {from} to {to}', {
        from: names.get(link.source) ?? '',
        to: names.get(link.target) ?? '',
      }),
    }))
  }, [graph, links])

  const onNodesChange = (changes: NodeChangeset<StepNode>) => {
    const moved: Record<string, { x: number; y: number }> = {}
    let ended = false
    for (const node of nodes)
      for (const item of changes.getForNode(node.id)) {
        if (item.type === 'dimensions' && item.dimensions) {
          const size = item.dimensions
          setSizes((current) => ({ ...current, [node.id]: size }))
        } else if (item.type === 'position' && item.position) {
          moved[node.id] = item.position
          ended ||= !item.dragging
        } else if (item.type === 'select') {
          if (item.selected) select(node.id)
          else if (node.id === selected) select(undefined)
        }
      }
    if (Object.keys(moved).length === 0) return
    if (!ended) {
      setMoving((current) => ({ ...current, ...moved }))
      return
    }
    setMoving({})
    const place = (step: GraphNode) => {
      const to = moved[step.id] ?? moving[step.id]
      return to ? { ...step, position: { x: Math.round(to.x), y: Math.round(to.y) } } : step
    }
    change({ ...graph, nodes: graph.nodes.map(place) }, `move.${Object.keys(moved).join()}`)
  }

  const onEdgesChange = (changes: EdgeChangeset) => {
    const selection = new Set(links)
    for (const edge of edges)
      for (const item of changes.getForEdge(edge.id))
        if (item.type === 'select') selection[item.selected ? 'add' : 'delete'](edge.id)
    setLinks([...selection])
  }

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={NODE_TYPES}
      onNodesChange={onNodesChange}
      onEdgesChange={onEdgesChange}
      onConnect={({ source, sourceHandle, target }) =>
        change(connect(graph, source, sourceHandle ?? 'out', target))
      }
      isValidConnection={({ source, sourceHandle, target }) =>
        canConnect(graph, source, sourceHandle ?? 'out', target)
      }
      onDelete={({ nodes: gone, edges: cut }) =>
        change(
          removeSteps(
            disconnect(
              graph,
              cut.map((edge) => edge.id),
            ),
            gone.map((node) => node.id),
          ),
        )
      }
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes(STEP_TYPE)) event.preventDefault()
      }}
      onDrop={(event) => {
        const type = event.dataTransfer.getData(STEP_TYPE)
        if (type) add(type, screenToFlowPosition({ x: event.clientX - 110, y: event.clientY - 28 }))
      }}
      deleteKeyCode={['Delete', 'Backspace']}
      multiSelectionKeyCode={null}
      selectionKeyCode={null}
      fitViewOptions={FIT}
      minZoom={0.3}
      maxZoom={1.5}
      connectionRadius={32}
      ariaLabelConfig={{
        'node.a11yDescription.default': t(
          'Press Enter to open the settings, the arrow keys to move the step and Delete to remove it.',
        ),
        'edge.a11yDescription.default': t(
          'Press Enter to select the connection, Delete to remove it.',
        ),
        'controls.ariaLabel': t('Control Panel'),
        'controls.zoomIn.ariaLabel': t('Zoom In'),
        'controls.zoomOut.ariaLabel': t('Zoom Out'),
        'controls.fitView.ariaLabel': t('Fit View'),
        'handle.ariaLabel': t('Handle'),
      }}
    >
      <Background gap={24} size={1.25} color="var(--color-fill)" />
      <Controls showInteractive={false} />
    </ReactFlow>
  )
}

function Step({ data: { step, problem }, selected }: NodeProps<StepNode>) {
  const ports = portsOf(step)
  const edge = selected
    ? 'shadow-[0_0_0_3px_#f3f6f1,var(--shadow-float)]!'
    : problem === 'error'
      ? 'shadow-[0_0_0_2.5px_#ffb5a5]!'
      : ''
  return (
    <div className={`w-max max-w-none min-w-62 paper ${edge}`}>
      {!isTrigger(step.type) && <Handle type="target" position={Position.Top} />}
      <div className="flex min-w-62 items-center gap-2.5 p-3">
        <KindIcon type={step.type} size={34} />
        <div className="min-w-0 flex-1">
          <p className="max-w-60 text-[0.9375rem] leading-snug font-semibold wrap-anywhere">
            {step.name}
          </p>
          <p className="text-tiny text-ink-soft">{kindOf(step.type).title}</p>
        </div>
        {problem && (
          <TriangleAlert
            size={16}
            className={`mt-0.5 shrink-0 ${problem === 'error' ? 'text-bad' : 'text-ink-soft'}`}
            aria-label={problem === 'error' ? t('Has a problem') : t('Has a note')}
          />
        )}
      </div>
      {ports.length === 1 ? (
        <Handle id={ports[0]} type="source" position={Position.Bottom} />
      ) : (
        <ul className="flex divide-x divide-rule border-t border-rule">
          {ports.map((port) => (
            <li
              key={port}
              className="relative min-w-24 flex-auto px-3 pt-1.5 pb-2.5 text-center text-tiny leading-tight whitespace-nowrap"
            >
              {portLabel(step, port)}
              <Handle id={port} type="source" position={Position.Bottom} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
