import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { client, fieldErrors, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useCan, useWorkflows } from '../../api/queries'
import { RUN_LABELS, Status } from '../../ui/Status'
import { Button, Dialog, Empty, ErrorNote, Field, Loading, PageHead, Time } from '../../ui/kit'
import { StartDialog } from '../runs/StartDialog'

type Workflow = Schemas['WorkflowOut']

export function WorkflowList() {
  const [search, setSearch] = useSearchParams()
  const archived = search.get('archived') === 'true'
  const workflows = useWorkflows(archived)
  const canEdit = useCan('workflow:edit')
  const canStart = useCan('run:start')
  const [creating, setCreating] = useState(false)
  const [starting, setStarting] = useState<Workflow | null>(null)

  return (
    <>
      <PageHead
        title="Workflows"
        actions={
          canEdit && (
            <Button tone="primary" onClick={() => setCreating(true)}>
              <Plus size={17} aria-hidden />
              New workflow
            </Button>
          )
        }
      >
        A published version never changes. Drafts can be edited at any time.
      </PageHead>
      {workflows.isPending ? (
        <Loading what="workflows" />
      ) : workflows.isError ? (
        <ErrorNote error={workflows.error} retry={() => void workflows.refetch()} />
      ) : (
        <>
          {workflows.data.length === 0 ? (
            <Empty title={archived ? 'Nothing is archived' : 'There are no workflows yet'}>
              {!archived && canEdit && 'Create one from an example, or start with an empty page.'}
            </Empty>
          ) : (
            <ul className="paper max-w-6xl px-4 sm:px-7">
              {workflows.data.map((workflow) => (
                <li
                  key={workflow.id}
                  className="grid items-center gap-x-8 gap-y-3 border-b border-rule py-5 last:border-0 md:grid-cols-[minmax(0,1fr)_14rem_6rem]"
                >
                  <div>
                    <Link
                      to={`/workflows/${workflow.id}`}
                      className="text-[1.5rem] leading-tight tracking-[-0.014em] text-ink"
                    >
                      {workflow.name}
                    </Link>
                    <p className="mt-0.5 max-w-[68ch]">{workflow.description}</p>
                    <p className="mt-1 text-small text-ink-soft">{publication(workflow)}</p>
                  </div>
                  <div>
                    {workflow.last_run ? (
                      <>
                        <Status
                          status={workflow.last_run.status}
                          label={RUN_LABELS[workflow.last_run.status]}
                        />
                        <p className="mt-0.5 text-small">
                          <Link to={`/runs/${workflow.last_run.id}`}>
                            Last run <Time value={workflow.last_run.created_at} />
                          </Link>
                        </p>
                      </>
                    ) : (
                      <span className="text-ink-soft">Has not run yet</span>
                    )}
                  </div>
                  {canStart && !archived && (
                    <Button
                      className="max-md:justify-self-start"
                      disabled={workflow.latest_version === null}
                      title={workflow.latest_version === null ? 'Publish it first' : undefined}
                      aria-label={`Start ${workflow.name}`}
                      onClick={() => setStarting(workflow)}
                    >
                      <Play size={16} aria-hidden />
                      Start
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <p className="mt-4 -ml-2.5">
        <button
          type="button"
          className="button button-quiet"
          onClick={() => setSearch(archived ? {} : { archived: 'true' })}
        >
          {archived ? 'Show active workflows' : 'Show archived workflows'}
        </button>
      </p>
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
      {starting && <StartDialog workflow={starting} onClose={() => setStarting(null)} />}
    </>
  )
}

export function publication(workflow: Workflow): string {
  if (workflow.latest_version === null) return 'Draft, not published yet'
  return `Version ${workflow.latest_version} is published${workflow.has_unpublished_changes ? ', the draft has newer changes' : ''}`
}

function CreateDialog({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState('')
  const [template, setTemplate] = useState('')
  const templates = useQuery({
    queryKey: ['templates'],
    queryFn: () => send(client.GET('/api/v1/workflow-templates')),
    staleTime: Infinity,
  })
  const navigate = useNavigate()
  const queries = useQueryClient()
  const create = useMutation({
    mutationFn: () => {
      const chosen = templates.data?.find((item) => item.key === template)
      return send(
        client.POST('/api/v1/workflows', {
          body: { name, description: chosen?.description ?? '', graph: chosen?.graph ?? null },
        }),
      )
    },
    onSuccess: (workflow) => {
      void queries.invalidateQueries({ queryKey: ['workflows'] })
      void navigate(`/workflows/${workflow.id}/edit`)
    },
  })
  const options = [
    { key: '', name: 'Empty page', description: 'Add every step yourself.' },
    ...(templates.data ?? []),
  ]
  return (
    <Dialog title="New workflow" onClose={onClose}>
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault()
          // A double click makes one workflow. Afterwards the page changes.
          if (create.isIdle || create.isError) create.mutate()
        }}
      >
        {create.isError && <ErrorNote error={create.error} />}
        <Field label="Name" error={fieldErrors(create.error).name}>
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
        <fieldset>
          <legend className="mb-1.5 font-medium">Start from</legend>
          <div className="space-y-1.5">
            {options.map((option) => (
              <label
                key={option.key}
                className="flex cursor-pointer gap-3 rounded-panel bg-well px-4 py-3 has-checked:bg-stamp-pale"
              >
                <input
                  type="radio"
                  name="template"
                  className="mt-1 size-4 shrink-0"
                  checked={template === option.key}
                  onChange={() => setTemplate(option.key)}
                />
                <span>
                  <span className="block font-medium">{option.name}</span>
                  <span className="block text-small text-ink-soft">{option.description}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Close</Button>
          <Button type="submit" tone="primary" busy={create.isPending}>
            Create workflow
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
