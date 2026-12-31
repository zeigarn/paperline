import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PencilLine, Play } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { client, fieldErrors, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useCan, useRuns, useVersion, useVersions, useWorkflow } from '../../api/queries'
import {
  Button,
  Dialog,
  Empty,
  ErrorNote,
  Field,
  Loading,
  MoreButton,
  PageHead,
  Time,
} from '../../ui/kit'
import { useNotify } from '../../ui/notices'
import { inOrder, kindOf, portLabel, portsOf } from '../../workflow/nodeTypes'
import { StartDialog } from '../runs/StartDialog'
import { RunTable } from '../runs/RunList'
import { publication } from './WorkflowList'

type Workflow = Schemas['WorkflowOut']

export function WorkflowPage() {
  const id = useParams().id ?? ''
  const workflow = useWorkflow(id)
  if (workflow.isPending) return <Loading what="the workflow" />
  if (workflow.isError)
    return <ErrorNote error={workflow.error} retry={() => void workflow.refetch()} />
  return <WorkflowView workflow={workflow.data} />
}

function WorkflowView({ workflow }: { workflow: Workflow }) {
  const canEdit = useCan('workflow:edit')
  const canStart = useCan('run:start') && !workflow.archived && workflow.latest_version !== null
  const [open, setOpen] = useState<'start' | 'details' | null>(null)
  const runs = useRuns({ workflow_id: workflow.id })
  const items = runs.data?.pages.flatMap((page) => page.items) ?? []
  const [chosen, setChosen] = useState<number | null>(null)
  const number = chosen ?? workflow.latest_version

  return (
    <>
      <PageHead
        title={workflow.name}
        actions={
          <>
            {canEdit && <Button onClick={() => setOpen('details')}>Name and archive</Button>}
            {canEdit && (
              <Link to={`/workflows/${workflow.id}/edit`} className="button">
                <PencilLine size={16} aria-hidden />
                Edit draft
              </Link>
            )}
            {canStart && (
              <Button tone="primary" onClick={() => setOpen('start')}>
                <Play size={16} aria-hidden />
                Start
              </Button>
            )}
          </>
        }
      >
        {workflow.description && <p>{workflow.description}</p>}
        <p>
          {publication(workflow)}
          {workflow.archived && '. This workflow is archived and cannot be started.'}
        </p>
      </PageHead>
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <section aria-labelledby="runs-title" className="min-w-0">
          <h2 id="runs-title" className="mb-2">
            Runs
          </h2>
          {runs.isPending ? (
            <Loading what="runs" />
          ) : runs.isError ? (
            <ErrorNote error={runs.error} />
          ) : (
            <div className="sheet">
              {items.length === 0 ? (
                <Empty title="This workflow has not run yet" />
              ) : (
                <RunTable runs={items} showWorkflow={false} />
              )}
            </div>
          )}
          <MoreButton query={runs} />
        </section>
        <div className="space-y-6">
          <Versions workflowId={workflow.id} chosen={number} choose={setChosen} />
          {number !== null && <Steps workflowId={workflow.id} number={number} />}
        </div>
      </div>
      {open === 'start' && <StartDialog workflow={workflow} onClose={() => setOpen(null)} />}
      {open === 'details' && <DetailsDialog workflow={workflow} onClose={() => setOpen(null)} />}
    </>
  )
}

function Versions({
  workflowId,
  chosen,
  choose,
}: {
  workflowId: string
  chosen: number | null
  choose: (number: number) => void
}) {
  const versions = useVersions(workflowId)
  return (
    <section aria-labelledby="versions-title">
      <h2 id="versions-title" className="mb-2">
        Published versions
      </h2>
      <div className="sheet">
        {versions.isPending ? (
          <Loading what="versions" />
        ) : versions.isError ? (
          <ErrorNote error={versions.error} />
        ) : versions.data.length === 0 ? (
          <Empty title="Nothing is published">An administrator publishes the draft.</Empty>
        ) : (
          <ol className="max-h-80 divide-y divide-rule overflow-y-auto">
            {versions.data.map((version) => (
              <li key={version.id}>
                <button
                  type="button"
                  aria-pressed={version.version_number === chosen}
                  onClick={() => choose(version.version_number)}
                  className="w-full cursor-pointer px-4 py-2.5 text-left hover:bg-ledger aria-pressed:bg-stamp-pale"
                >
                  <span className="font-medium">Version {version.version_number}</span>
                  <span className="block text-[0.93rem] text-ink-soft">
                    {version.published_by.display_name}, <Time value={version.created_at} />
                  </span>
                  {version.note && <span className="block text-[0.93rem]">{version.note}</span>}
                </button>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  )
}

/** The steps of a version as text. Says the same as the picture in the editor. */
function Steps({ workflowId, number }: { workflowId: string; number: number }) {
  const version = useVersion(workflowId, number)
  if (!version.data) return version.isError ? <ErrorNote error={version.error} /> : null
  const { graph } = version.data
  const names = new Map((graph.nodes ?? []).map((node) => [node.id, node.name]))
  return (
    <section aria-labelledby="steps-title">
      <h2 id="steps-title" className="mb-2">
        Steps of version {number}
      </h2>
      <ol className="sheet divide-y divide-rule">
        {inOrder(graph).map((node) => {
          const kind = kindOf(node.type)
          const Icon = kind.icon
          return (
            <li key={node.id} className="flex gap-3 px-4 py-2.5">
              <Icon size={18} className="mt-0.5 shrink-0 text-ink-soft" aria-hidden />
              <div>
                <p className="font-medium">{node.name}</p>
                <ul className="text-[0.93rem] text-ink-soft">
                  {portsOf(node).flatMap((port) =>
                    (graph.edges ?? [])
                      .filter((edge) => edge.source === node.id && edge.port === port)
                      .map((edge) => (
                        <li key={`${port}-${edge.target}`}>
                          {portLabel(node, port)}: {names.get(edge.target)}
                        </li>
                      )),
                  )}
                </ul>
              </div>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

function DetailsDialog({ workflow, onClose }: { workflow: Workflow; onClose: () => void }) {
  const [name, setName] = useState(workflow.name)
  const [description, setDescription] = useState(workflow.description)
  const queries = useQueryClient()
  const notify = useNotify()
  const save = useMutation({
    mutationFn: (body: Schemas['WorkflowUpdate']) =>
      send(
        client.PATCH('/api/v1/workflows/{workflow_id}', {
          params: { path: { workflow_id: workflow.id } },
          body,
        }),
      ),
    onSuccess: (updated, body) => {
      queries.setQueryData(['workflow', workflow.id], updated)
      void queries.invalidateQueries({ queryKey: ['workflows'] })
      notify(
        body.archived === true
          ? 'Archived'
          : body.archived === false
            ? 'Restored'
            : 'Changes saved',
      )
      onClose()
    },
  })
  const errors = fieldErrors(save.error)
  return (
    <Dialog title="Name and archive" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate({ name, description })
        }}
      >
        {save.isError && <ErrorNote error={save.error} />}
        <Field label="Name" error={errors.name}>
          {(props) => (
            <input
              {...props}
              className="input"
              required
              maxLength={100}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
        <Field label="Description" optional error={errors.description}>
          {(props) => (
            <textarea
              {...props}
              className="input"
              maxLength={1000}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          )}
        </Field>
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            tone={workflow.archived ? undefined : 'danger'}
            className="mr-auto"
            disabled={save.isPending}
            onClick={() => save.mutate({ archived: !workflow.archived })}
          >
            {workflow.archived ? 'Restore' : 'Archive'}
          </Button>
          <Button onClick={onClose}>Close</Button>
          <Button type="submit" tone="primary" busy={save.isPending}>
            Save changes
          </Button>
        </div>
        <p className="text-[0.93rem] text-ink-soft">
          An archived workflow cannot be started. Its runs and versions stay.
        </p>
      </form>
    </Dialog>
  )
}
