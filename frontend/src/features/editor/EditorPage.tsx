import { ReactFlowProvider } from '@xyflow/react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlignVerticalSpaceAround,
  ArrowLeft,
  Check,
  ListTree,
  Plus,
  Redo2,
  Spline,
  TriangleAlert,
  Undo2,
} from 'lucide-react'
import { useEffect, useEffectEvent, useMemo, useRef, useState } from 'react'
import { Link, useBlocker, useNavigate, useParams } from 'react-router'
import { ApiError, client, messageOf, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useCan, useDraft, useNodeTypes, useWorkflow } from '../../api/queries'
import { count } from '../../format'
import { t } from '../../i18n'
import { fromServer } from '../../i18n/server'
import { Button, Choice, Dialog, ErrorNote, Field, Loading } from '../../ui/kit'
import { useNotify } from '../../ui/notices'
import { addStep, asDraft, tidy } from '../../workflow/edit'
import type { Draft } from '../../workflow/edit'
import { KindIcon } from '../../workflow/KindIcon'
import { inOrder, isTrigger, kindOf, portLabel, portsOf } from '../../workflow/nodeTypes'
import { Canvas } from './Canvas'
import { useHistory } from './history'
import { IconButton } from './inputs'
import { Palette } from './Palette'
import { IssueLine, StepPanel } from './Panel'

type Issue = Schemas['Issue']

export default function EditorPage() {
  const id = useParams().id ?? ''
  const workflow = useWorkflow(id)
  const draft = useDraft(id)
  const error = workflow.error ?? draft.error
  if (error)
    return (
      <div className="p-6">
        <ErrorNote error={error} retry={() => void draft.refetch()} />
      </div>
    )
  if (!workflow.data || !draft.data)
    return (
      <div className="px-6">
        <Loading what="the editor" />
      </div>
    )
  return (
    <ReactFlowProvider>
      <Editor key={id} workflow={workflow.data} draft={draft.data} />
    </ReactFlowProvider>
  )
}

/** The value after it has not changed for a moment. */
function useSettled<Value>(value: Value, milliseconds: number): Value {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), milliseconds)
    return () => window.clearTimeout(timer)
  }, [value, milliseconds])
  return settled
}

function useIssues(id: string, graph: Draft, first: Issue[]) {
  const settled = useSettled(graph, 350)
  const query = useQuery({
    queryKey: ['draft-issues', id, settled],
    queryFn: () =>
      send(
        client.POST('/api/v1/workflows/{workflow_id}/draft/validate', {
          params: { path: { workflow_id: id } },
          body: settled,
        }),
      ),
    placeholderData: (previous) => previous ?? first,
    gcTime: 10_000,
    staleTime: Infinity,
  })
  return {
    issues: query.data ?? first,
    error: query.error,
    isCurrent: settled === graph && !query.isPlaceholderData && !query.isFetching,
  }
}

type DialogName = 'add' | 'publish' | 'conflict'

function Editor({
  workflow,
  draft,
}: {
  workflow: Schemas['WorkflowOut']
  draft: Schemas['DraftOut']
}) {
  const history = useHistory(asDraft(draft.graph))
  const { graph, change } = history
  const [saved, setSaved] = useState(() => ({
    graph: asDraft(draft.graph),
    revision: draft.revision,
  }))
  const [chosen, setChosen] = useState<string>()
  const [dialog, setDialog] = useState<DialogName>()
  const [view, setView] = useState<'picture' | 'list'>(() =>
    window.matchMedia('(min-width: 64rem)').matches ? 'picture' : 'list',
  )
  const { issues, error: checkError, isCurrent } = useIssues(workflow.id, graph, draft.issues)
  const nodeTypes = useNodeTypes().data
  const canPublish = useCan('workflow:publish')
  const queries = useQueryClient()
  const notify = useNotify()
  const navigate = useNavigate()
  // After publishing there is nothing left to save, even if this page was not drawn again yet.
  const finished = useRef(false)
  const changed = useMemo(
    () => JSON.stringify(graph) !== JSON.stringify(saved.graph),
    [graph, saved.graph],
  )
  const node = graph.nodes.find((item) => item.id === chosen)
  const errors = issues.filter((issue) => issue.severity === 'error')

  const save = useMutation({
    mutationFn: (revision: number) =>
      send(
        client.PUT('/api/v1/workflows/{workflow_id}/draft', {
          params: {
            path: { workflow_id: workflow.id },
            header: { 'if-match': `"${revision}"` },
          },
          body: graph,
        }),
      ).then((result) => ({ graph, revision: result.revision })),
    onSuccess: (result) => {
      setSaved(result)
      setDialog((current) => (current === 'conflict' ? undefined : current))
      void queries.invalidateQueries({ queryKey: ['workflow', workflow.id], exact: true })
      void queries.invalidateQueries({ queryKey: ['workflows'] })
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 412) setDialog('conflict')
    },
  })
  const saveNow = () => save.mutate(saved.revision, { onSuccess: () => notify(t('Draft saved')) })

  const add = (type: string, position?: { x: number; y: number }) => {
    const result = addStep(graph, type, position ? undefined : chosen, position)
    change(result.graph)
    setChosen(result.id)
    setDialog(undefined)
  }

  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if (!(event.ctrlKey || event.metaKey)) return
    const key = event.key.toLowerCase()
    if (key === 's') {
      event.preventDefault()
      if (changed && !save.isPending) saveNow()
      return
    }
    // Inside a text field, the browser undoes the typing itself.
    if ((event.target as Element).closest('input, textarea, select, dialog')) return
    if (key === 'z' && !event.shiftKey) history.undo()
    else if (key === 'y' || (key === 'z' && event.shiftKey)) history.redo()
    else return
    event.preventDefault()
  })
  const onLeave = useEffectEvent((event: BeforeUnloadEvent) => {
    if (changed) event.preventDefault()
  })
  useEffect(() => {
    const key = (event: KeyboardEvent) => onKey(event)
    const leave = (event: BeforeUnloadEvent) => onLeave(event)
    window.addEventListener('keydown', key)
    window.addEventListener('beforeunload', leave)
    return () => {
      window.removeEventListener('keydown', key)
      window.removeEventListener('beforeunload', leave)
    }
  }, [])
  useEffect(() => {
    document.title = `${t('Edit {name}', { name: workflow.name })} | Paperline`
  }, [workflow.name])

  const problems = useMemo(() => {
    const result = new Map<string, 'error' | 'warning'>()
    for (const issue of issues)
      for (const id of issue.node_ids)
        if (result.get(id) !== 'error') result.set(id, issue.severity)
    return result
  }, [issues])
  const hasTrigger = graph.nodes.some((item) => isTrigger(item.type))

  return (
    <div
      data-full-screen
      className="mt-3 flex min-h-[calc(100dvh-4.5rem)] flex-col pb-20 md:pb-0 lg:h-[calc(100dvh-4.5rem)] lg:min-h-0 lg:overflow-hidden"
    >
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 md:px-8 xl:px-12">
        <Link
          to={`/workflows/${workflow.id}`}
          aria-label={t('Back to the workflow')}
          className="icon-button -ml-2"
        >
          <ArrowLeft size={18} aria-hidden />
        </Link>
        <div className="min-w-56 flex-1">
          <h1 className="text-[1.625rem] leading-snug tracking-[-0.016em] wrap-anywhere">
            {workflow.name}
          </h1>
          <p role="status" className="text-small text-ink-soft">
            {save.isPending ? t('Saving') : changed ? t('Not saved yet') : t('Draft is saved')}
          </p>
        </div>
        <ProblemCount
          canPublish={canPublish}
          errors={errors.length}
          notes={issues.length - errors.length}
          show={() => setChosen(undefined)}
        />
        <div className="flex flex-wrap items-center gap-2">
          <IconButton label={t('Undo')} disabled={!history.canUndo} onClick={history.undo}>
            <Undo2 size={18} aria-hidden />
          </IconButton>
          <IconButton label={t('Redo')} disabled={!history.canRedo} onClick={history.redo}>
            <Redo2 size={18} aria-hidden />
          </IconButton>
          <IconButton
            label={t('Arrange the steps')}
            disabled={graph.nodes.length < 2}
            onClick={() => change(tidy(graph))}
          >
            <AlignVerticalSpaceAround size={18} aria-hidden />
          </IconButton>
          <Button busy={save.isPending} disabled={!changed || save.isPending} onClick={saveNow}>
            {t('Save')}
          </Button>
          {canPublish && (
            <Button tone="primary" onClick={() => setDialog('publish')}>
              {t('Publish')}
            </Button>
          )}
        </div>
      </header>
      {save.isError && dialog !== 'conflict' && dialog !== 'publish' && (
        <div className="px-5">
          <ErrorNote error={save.error} />
        </div>
      )}
      {checkError && (
        <p role="alert" className="px-5 py-2 text-bad">
          {t('The workflow cannot be checked right now.')} {messageOf(checkError)}
        </p>
      )}
      <div className="grid min-h-0 flex-1 border-t border-rule lg:grid-cols-[minmax(0,1fr)_25rem] xl:grid-cols-[15.5rem_minmax(0,1fr)_26rem]">
        <div className="hidden overflow-y-auto py-4 pr-3 pl-10 xl:block">
          <Palette add={add} hasTrigger={hasTrigger} />
        </div>
        <div className="relative flex min-h-0 min-w-0 flex-col bg-desk-deep">
          <div className="z-10 flex items-center gap-2 p-3 *:pointer-events-auto lg:pointer-events-none lg:absolute lg:top-0 lg:left-0">
            <Choice
              label={t('View')}
              value={view}
              options={[
                {
                  value: 'picture',
                  label: (
                    <>
                      <Spline size={16} aria-hidden />
                      {t('Picture')}
                    </>
                  ),
                },
                {
                  value: 'list',
                  label: (
                    <>
                      <ListTree size={16} aria-hidden />
                      {t('List')}
                    </>
                  ),
                },
              ]}
              onChange={setView}
            />
            <Button className="xl:hidden" onClick={() => setDialog('add')}>
              <Plus size={16} aria-hidden />
              {t('Add step')}
            </Button>
          </div>
          <div
            className={`relative min-h-0 flex-1 ${view === 'picture' ? 'h-[30rem] lg:h-auto' : 'overflow-y-auto lg:pt-15'}`}
          >
            {graph.nodes.length === 0 ? (
              <div className="mx-auto max-w-[44ch] px-6 py-16 text-center">
                <p className="font-semibold">{t('This workflow is empty')}</p>
                <p className="mt-1 text-ink-soft">
                  {t(
                    'Begin with a start: somebody fills in a form, or uploads a document. Then add what should happen next.',
                  )}
                </p>
              </div>
            ) : view === 'picture' ? (
              <Canvas
                graph={graph}
                selected={chosen}
                problems={problems}
                select={setChosen}
                change={change}
                add={add}
              />
            ) : (
              <StepList graph={graph} chosen={chosen} choose={setChosen} problems={problems} />
            )}
          </div>
        </div>
        <aside aria-label={t('Details')} className="paper min-h-0 lg:overflow-y-auto">
          {node ? (
            <StepPanel
              key={node.id}
              graph={graph}
              node={node}
              issues={issues}
              defaults={nodeTypes?.find((item) => item.name === node.type)}
              change={change}
              close={() => setChosen(undefined)}
            />
          ) : (
            <Problems graph={graph} issues={issues} choose={setChosen} />
          )}
        </aside>
      </div>
      {dialog === 'add' && (
        <Dialog title={t('Add a step')} onClose={() => setDialog(undefined)}>
          {node && !isTrigger(node.type) && (
            <p className="mb-4 text-ink-soft">
              {t('It is placed after “{step}”.', { step: node.name })}
            </p>
          )}
          <Palette add={add} hasTrigger={hasTrigger} details />
        </Dialog>
      )}
      {dialog === 'publish' && (
        <PublishDialog
          workflow={workflow}
          errors={errors}
          isCurrent={isCurrent}
          getRevision={async () =>
            changed ? (await save.mutateAsync(saved.revision)).revision : saved.revision
          }
          onPublished={() => {
            finished.current = true
            void navigate(`/workflows/${workflow.id}`)
          }}
          onClose={() => setDialog(undefined)}
        />
      )}
      {dialog === 'conflict' && (
        <ConflictDialog
          workflowId={workflow.id}
          busy={save.isPending}
          load={(newer) => {
            history.load(asDraft(newer.graph))
            setSaved({ graph: asDraft(newer.graph), revision: newer.revision })
            setDialog(undefined)
          }}
          replace={(newer) =>
            save.mutate(newer.revision, { onSuccess: () => notify(t('Draft saved')) })
          }
          onClose={() => setDialog(undefined)}
        />
      )}
      <LeaveDialog
        isUnsaved={() => changed && !finished.current}
        save={() => save.mutateAsync(saved.revision)}
        saving={save.isPending}
      />
    </div>
  )
}

function ProblemCount({
  canPublish,
  errors,
  notes,
  show,
}: {
  canPublish: boolean
  errors: number
  notes: number
  show: () => void
}) {
  if (errors === 0)
    return (
      <button type="button" onClick={show} className="button button-quiet">
        <Check size={17} aria-hidden />
        {canPublish ? t('Can be published') : t('Ready for an administrator to publish')}
        {notes > 0 && `, ${count(notes, 'note')}`}
      </button>
    )
  return (
    <button type="button" onClick={show} className="button button-danger">
      <TriangleAlert size={17} aria-hidden />
      {count(errors, 'problem')}
    </button>
  )
}

/** The workflow as a list. Shows the same as the picture. */
function StepList({
  graph,
  chosen,
  choose,
  problems,
}: {
  graph: Draft
  chosen: string | undefined
  choose: (id: string) => void
  problems: Map<string, 'error' | 'warning'>
}) {
  const names = new Map(graph.nodes.map((node) => [node.id, node.name]))
  return (
    <ol aria-label={t('Steps')} className="space-y-1.5 px-3 pb-4">
      {inOrder(graph).map((node) => {
        const kind = kindOf(node.type)
        const problem = problems.get(node.id)
        return (
          <li key={node.id}>
            <button
              type="button"
              aria-pressed={node.id === chosen}
              onClick={() => choose(node.id)}
              className="flex w-full cursor-pointer paper gap-3.5 px-4 py-3.5 text-left aria-pressed:shadow-[inset_0_0_0_2px_var(--color-stamp)]"
            >
              <KindIcon type={node.type} size={36} />
              <span className="min-w-0 flex-1">
                <span className="block font-semibold wrap-anywhere">{node.name}</span>
                <span className="block text-small text-ink-soft">{kind.title}</span>
                {portsOf(node).map((port) => {
                  const targets = graph.edges
                    .filter((link) => link.source === node.id && link.port === port)
                    .map((link) => names.get(link.target))
                  return targets.length > 0 ? (
                    <span key={port} className="block text-small">
                      {portLabel(node, port)}: {targets.join(', ')}
                    </span>
                  ) : null
                })}
              </span>
              {problem && (
                <TriangleAlert
                  size={17}
                  className={`mt-0.5 shrink-0 ${problem === 'error' ? 'text-bad' : 'text-ink-soft'}`}
                  aria-label={problem === 'error' ? t('Has a problem') : t('Has a note')}
                />
              )}
            </button>
          </li>
        )
      })}
    </ol>
  )
}

function Problems({
  graph,
  issues,
  choose,
}: {
  graph: Draft
  issues: Issue[]
  choose: (id: string) => void
}) {
  const known = new Set(graph.nodes.map((node) => node.id))
  const sorted = [...issues].sort((a, b) => a.severity.localeCompare(b.severity))
  return (
    <section aria-label={t('Problems')} className="px-5 py-4">
      <h2>{issues.length === 0 ? t('No problems') : t('Before you publish')}</h2>
      <p className="mt-1 text-ink-soft">
        {graph.nodes.length === 0
          ? t('Problems appear here while you build.')
          : t('Choose a step to change its settings.')}
      </p>
      <ul className="mt-4 space-y-1">
        {sorted.map((issue, index) => {
          const target = issue.node_ids.find((id) => known.has(id))
          if (!target)
            return (
              <li key={index} className="px-2 py-1.5">
                <IssueLine issue={issue} text={fromServer(issue.message)} />
              </li>
            )
          return (
            <li key={index}>
              <button
                type="button"
                className="flex w-full cursor-pointer rounded-control px-2 py-1.5 text-left hover:bg-well"
                onClick={() => choose(target)}
              >
                <IssueLine issue={issue} text={fromServer(issue.message)} />
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function PublishDialog({
  workflow,
  errors,
  isCurrent,
  getRevision,
  onPublished,
  onClose,
}: {
  workflow: Schemas['WorkflowOut']
  errors: Issue[]
  isCurrent: boolean
  getRevision: () => Promise<number>
  onPublished: () => void
  onClose: () => void
}) {
  const [note, setNote] = useState('')
  const queries = useQueryClient()
  const notify = useNotify()
  const publish = useMutation({
    mutationFn: async () => {
      const revision = await getRevision()
      return send(
        client.POST('/api/v1/workflows/{workflow_id}/versions', {
          params: { path: { workflow_id: workflow.id } },
          body: { revision, note },
        }),
      )
    },
    onSuccess: async (version) => {
      await queries.invalidateQueries({ queryKey: ['workflow', workflow.id] })
      void queries.invalidateQueries({ queryKey: ['workflows'] })
      notify(t('Version {number} published', { number: version.version_number }))
      onPublished()
    },
  })
  const next = (workflow.latest_version ?? 0) + 1
  return (
    <Dialog title={t('Publish version {number}', { number: next })} onClose={onClose}>
      {errors.length > 0 ? (
        <>
          <p>
            {errors.length === 1
              ? t('One problem has to be solved first.')
              : t('{count} problems have to be solved first.', { count: errors.length })}
          </p>
          <ul className="mt-3 space-y-2">
            {errors.slice(0, 6).map((issue, index) => (
              <li key={index}>
                <IssueLine issue={issue} text={fromServer(issue.message)} />
              </li>
            ))}
          </ul>
          <div className="mt-5 flex justify-end">
            <Button onClick={onClose}>{t('Close')}</Button>
          </div>
        </>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            publish.mutate()
          }}
        >
          <p>
            {t(
              'New runs use this version. Runs that are active finish with the version they started with.',
            )}
          </p>
          {publish.isError && <ErrorNote error={publish.error} />}
          <Field label={t('What has changed')} optional>
            {(props) => (
              <textarea
                {...props}
                className="input"
                rows={3}
                maxLength={1000}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
            )}
          </Field>
          <div className="flex justify-end gap-2">
            <Button onClick={onClose}>{t('Close')}</Button>
            <Button
              type="submit"
              tone="primary"
              busy={publish.isPending}
              disabled={!isCurrent || publish.isPending}
            >
              {t('Publish version {number}', { number: next })}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  )
}

function ConflictDialog({
  workflowId,
  busy,
  load,
  replace,
  onClose,
}: {
  workflowId: string
  busy: boolean
  load: (draft: Schemas['DraftOut']) => void
  replace: (draft: Schemas['DraftOut']) => void
  onClose: () => void
}) {
  const newer = useMutation<Schemas['DraftOut'], Error, 'load' | 'replace'>({
    mutationFn: () =>
      send(
        client.GET('/api/v1/workflows/{workflow_id}/draft', {
          params: { path: { workflow_id: workflowId } },
        }),
      ),
    onSuccess: (draft, choice) => (choice === 'load' ? load(draft) : replace(draft)),
  })
  const waiting = busy || newer.isPending
  return (
    <Dialog title={t('Somebody else changed this draft')} onClose={onClose}>
      <p>
        {t(
          'Another person, or you in another window, saved the draft after you opened it. Only one of the two can be kept.',
        )}
      </p>
      {newer.isError && <ErrorNote error={newer.error} />}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button disabled={waiting} onClick={() => newer.mutate('load')}>
          {t('Load the other one')}
        </Button>
        <Button tone="danger" disabled={waiting} onClick={() => newer.mutate('replace')}>
          {t('Replace it with mine')}
        </Button>
      </div>
    </Dialog>
  )
}

function LeaveDialog({
  isUnsaved,
  save,
  saving,
}: {
  isUnsaved: () => boolean
  save: () => Promise<unknown>
  saving: boolean
}) {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isUnsaved() && currentLocation.pathname !== nextLocation.pathname,
  )
  if (blocker.state !== 'blocked') return null
  return (
    <Dialog title={t('Save your changes?')} onClose={() => blocker.reset()}>
      <p>{t('The draft has changes that are not saved.')}</p>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button tone="danger" className="mr-auto" onClick={() => blocker.proceed()}>
          {t('Discard changes')}
        </Button>
        <Button onClick={() => blocker.reset()}>{t('Keep editing')}</Button>
        <Button
          tone="primary"
          busy={saving}
          onClick={() => {
            save().then(
              () => blocker.proceed(),
              () => blocker.reset(),
            )
          }}
        >
          {t('Save and leave')}
        </Button>
      </div>
    </Dialog>
  )
}
