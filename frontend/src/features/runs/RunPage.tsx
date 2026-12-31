import { useMutation, useQueryClient } from '@tanstack/react-query'
import { RotateCcw } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { client, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { isActive, useCan, useRun, useRunEvents } from '../../api/queries'
import { count, durationBetween, formatBytes, formatClock, humanise, joinWords } from '../../format'
import { lower, rich, t, word } from '../../i18n'
import type { Text } from '../../i18n'
import { fromChecks, fromServer } from '../../i18n/server'
import { Status, StatusIcon, lookOf, outcomeOf, runLabel } from '../../ui/Status'
import { Marked, Values } from '../../ui/Value'
import { Button, Dialog, ErrorNote, Loading, Notice, PageHead, Time } from '../../ui/kit'
import { useNotify } from '../../ui/notices'
import { KindIcon } from '../../workflow/KindIcon'
import { inOrder, isAi, isTrigger, kindOf, portLabel } from '../../workflow/nodeTypes'
import type { GraphNode } from '../../workflow/nodeTypes'
import { EarlierRuns } from './EarlierRuns'

type Run = Schemas['RunDetail']
type NodeRun = Schemas['NodeRunOut']

export function RunPage() {
  const id = useParams().id ?? ''
  const run = useRun(id)
  if (run.isPending) return <Loading what="the run" />
  if (run.isError) return <ErrorNote error={run.error} retry={() => void run.refetch()} />
  return <RunView run={run.data} />
}

/** The step that a person most likely wants to see first. */
function mostRelevant(steps: NodeRun[]): string | undefined {
  const find = (status: string) => steps.find((step) => step.status === status)
  const last = steps.filter((step) => step.status === 'succeeded').at(-1)
  const rejected = steps.find((step) => outcomeOf(step) === 'rejected')
  return (find('failed') ?? find('waiting') ?? find('running') ?? rejected ?? last ?? steps[0])
    ?.node_id
}

function RunView({ run }: { run: Run }) {
  const [search, setSearch] = useSearchParams()
  const byId = new Map(run.nodes.map((node) => [node.node_id, node]))
  const order = inOrder(run.graph)
  const steps = order.flatMap((node) => byId.get(node.id) ?? [])
  const selected = byId.get(search.get('step') ?? '') ?? byId.get(mostRelevant(steps) ?? '')
  const definition = order.find((node) => node.id === selected?.node_id)
  const detail = useRef<HTMLDivElement>(null)
  const rejected = steps.some((step) => outcomeOf(step) === 'rejected')
  const select = (step: string) => {
    setSearch({ step }, { replace: true, preventScrollReset: true })
    // Below the list, the result would open where nobody sees it.
    if (!window.matchMedia('(min-width: 64rem)').matches)
      requestAnimationFrame(() => detail.current?.scrollIntoView({ block: 'start' }))
  }

  return (
    <>
      <PageHead title={run.workflow.name} actions={<Actions run={run} />}>
        <p className="flex flex-wrap items-center gap-x-5 gap-y-1">
          <Status
            status={rejected && run.status === 'succeeded' ? 'rejected' : run.status}
            label={rejected ? undefined : runLabel(run.status)}
          />
          <span>
            {rich('Started by {name}, {time}', {
              name: run.started_by.display_name,
              time: <Time value={run.created_at} />,
            })}
          </span>
          <Link to={`/workflows/${run.workflow.id}`}>
            {t('Version {number}', { number: run.version_number })}
          </Link>
          {run.rerun_of_id && (
            <Link to={`/runs/${run.rerun_of_id}`}>{t('Repeats an earlier run')}</Link>
          )}
          {run.document && (
            <a href={`/api/v1/documents/${run.document.id}/content`} download>
              {run.document.filename} ({formatBytes(run.document.size_bytes)})
            </a>
          )}
        </p>
      </PageHead>
      {run.status === 'failed' && run.error_message && (
        <div role="status" className="mb-8">
          <Notice tone="bad">
            <strong>
              {t('{step} failed.', {
                step: byId.get(run.error_node_id ?? '')?.name ?? t('A step'),
              })}
            </strong>{' '}
            {fromServer(run.error_message)}
          </Notice>
        </div>
      )}
      {run.same_document.length > 0 && (
        <div className="mb-8">
          <Notice tone="plain">
            <EarlierRuns
              runs={run.same_document}
              one={t('Another run used exactly the same file')}
              many={t('Other runs used exactly the same file')}
            />
          </Notice>
        </div>
      )}
      <div className="grid items-start gap-x-10 gap-y-8 lg:grid-cols-[minmax(17rem,21rem)_minmax(0,1fr)]">
        <Slip steps={steps} selected={selected?.node_id} select={select} />
        {selected && definition && (
          <div ref={detail} className="min-w-0 scroll-mt-4">
            <StepDetail run={run} step={selected} definition={definition} />
          </div>
        )}
      </div>
      <Log run={run} names={new Map(run.nodes.map((node) => [node.node_id, node.name]))} />
    </>
  )
}

/** What a run has done that a second run would do again. A failed request can have arrived too. */
function effectsOf(run: Run): string {
  const saved = run.nodes.some((step) => step.type === 'record.save' && step.status === 'succeeded')
  const tried = run.nodes.filter((step) => step.type === 'webhook.send' && step.attempt_count > 0)
  const sent = tried.some((step) => step.status === 'succeeded')
  return joinWords(
    [
      saved && t('saved values'),
      sent ? t('sent values to another system') : tried.length > 0 && t('perhaps sent values'),
    ].filter((text) => text !== false),
  )
}

function Actions({ run }: { run: Run }) {
  const allowed = useCan('run:start')
  const navigate = useNavigate()
  const notify = useNotify()
  const queries = useQueryClient()
  const [asking, setAsking] = useState<'cancel' | 'repeat' | null>(null)
  const effects = effectsOf(run)
  // One key for this page: a double click starts one run.
  const [key] = useState(() => crypto.randomUUID())
  const params = { path: { run_id: run.id } }

  const cancel = useMutation({
    mutationFn: () => send(client.POST('/api/v1/runs/{run_id}/cancel', { params })),
    onSuccess: () => notify(t('Run cancelled')),
    onSettled: () => {
      setAsking(null)
      void queries.invalidateQueries({ queryKey: ['run', run.id] })
    },
  })
  const repeat = useMutation({
    mutationFn: () =>
      send(
        client.POST('/api/v1/runs/{run_id}/rerun', {
          params: { ...params, header: { 'idempotency-key': key } },
        }),
      ),
    onSettled: () => setAsking(null),
    onSuccess: (next) => {
      notify(t('Run started'))
      void navigate(`/runs/${next.id}`)
    },
  })
  if (!allowed) return null
  return (
    <>
      {isActive(run.status) ? (
        <Button tone="danger" onClick={() => setAsking('cancel')}>
          {t('Cancel run')}
        </Button>
      ) : (
        <Button
          busy={repeat.isPending}
          onClick={() => (effects ? setAsking('repeat') : repeat.mutate())}
        >
          <RotateCcw size={16} aria-hidden />
          {t('Run again')}
        </Button>
      )}
      {(repeat.isError || cancel.isError) && <ErrorNote error={repeat.error ?? cancel.error} />}
      {asking === 'repeat' && (
        <Dialog title={t('Do all of this again?')} onClose={() => setAsking(null)}>
          <p>
            {t(
              'This run has {effects}. The new run starts from the beginning and can do the same a second time. What has already happened is not undone.',
              { effects },
            )}
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Button onClick={() => setAsking(null)}>{t('Leave it')}</Button>
            <Button tone="primary" busy={repeat.isPending} onClick={() => repeat.mutate()}>
              {t('Run again')}
            </Button>
          </div>
        </Dialog>
      )}
      {asking === 'cancel' && (
        <Dialog title={t('Cancel this run?')} onClose={() => setAsking(null)}>
          <p>
            {t(
              'Steps that have not finished will not run. A request that is being sent right now cannot be called back.',
            )}
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Button onClick={() => setAsking(null)}>{t('Keep it running')}</Button>
            <Button tone="danger" busy={cancel.isPending} onClick={() => cancel.mutate()}>
              {t('Cancel run')}
            </Button>
          </div>
        </Dialog>
      )}
    </>
  )
}

/** Like the slip that travels with a paper file: one line through all stations. */
function Slip({
  steps,
  selected,
  select,
}: {
  steps: NodeRun[]
  selected: string | undefined
  select: (id: string) => void
}) {
  const isQuiet = (step: NodeRun | undefined) =>
    step === undefined || ['skipped', 'pending', 'cancelled'].includes(step.status)
  return (
    <nav aria-label={t('Steps')} className="-mx-3">
      <ol>
        {steps.map((step, index) => (
          <li key={step.node_id} className="relative">
            {index < steps.length - 1 && (
              <span
                aria-hidden
                className={`absolute top-10 -bottom-3 left-[1.4375rem] z-10 border-l-2 ${isQuiet(steps[index + 1]) || isQuiet(step) ? 'border-dotted border-rule-strong/60' : 'border-stamp'}`}
              />
            )}
            <button
              type="button"
              aria-current={step.node_id === selected ? 'step' : undefined}
              onClick={() => select(step.node_id)}
              className={`grid w-full cursor-pointer grid-cols-[1.5rem_1fr_auto] gap-x-3 rounded-control px-3 py-3 text-left hover:bg-well aria-[current=step]:bg-fill ${isQuiet(step) ? 'text-ink-soft' : ''}`}
            >
              <span className="grid h-5.5 place-items-center">
                <StatusIcon status={outcomeOf(step)} size={20} />
              </span>
              <span className="min-w-0">
                <span className="block font-medium wrap-anywhere">{step.name}</span>
                <span className="block text-small text-ink-soft">
                  {kindOf(step.type).actor}, {lower(lookOf(outcomeOf(step)).label)}
                  {step.attempt_count > 1 && `, ${count(step.attempt_count, 'attempt')}`}
                </span>
              </span>
              <span className="text-small whitespace-nowrap text-ink-soft tabular-nums">
                {step.started_at &&
                  !isTrigger(step.type) &&
                  durationBetween(step.started_at, step.finished_at)}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </nav>
  )
}

/** The step "Check rules" writes sentences of the server, and nothing of a document alone. */
function inWords({ summary, problems }: Record<string, unknown>) {
  const read = (text: unknown) => (typeof text === 'string' ? fromChecks(text) : text)
  return {
    ...(summary === undefined ? {} : { summary: read(summary) }),
    ...(Array.isArray(problems)
      ? {
          problems: problems.map((item: { message?: unknown }) => ({
            ...item,
            message: read(item.message),
          })),
        }
      : {}),
  }
}

/** The approval repeats the results of the rules. All other values stay as they are. */
function decidedInWords({ decision, values }: Record<string, unknown>, run: Run) {
  const results = run.nodes
    .filter((node) => node.type === 'validate')
    .map((node) => node.output?.summary)
  return {
    ...(typeof decision === 'string' ? { decision: lower(fromServer(decision)) } : {}),
    ...(typeof values === 'object' && values !== null
      ? {
          values: Object.fromEntries(
            Object.entries(values).map(([key, value]: [string, unknown]) => [
              key,
              typeof value === 'string' && results.includes(value) ? fromChecks(value) : value,
            ]),
          ),
        }
      : {}),
  }
}

function StepDetail({ run, step, definition }: { run: Run; step: NodeRun; definition: GraphNode }) {
  const canDecide = useCan('approval:decide')
  const confirmed = run.nodes.some(
    (node) => node.type === 'approval' && node.taken_port === 'approved',
  )
  const text = step.type === 'document.read' ? step.output?.text : undefined
  const output = { ...step.output }
  if (typeof text === 'string') delete output.text
  if (step.type === 'validate') Object.assign(output, inWords(output))
  if (step.type === 'approval') Object.assign(output, decidedInWords(output, run))

  return (
    <section aria-label={step.name} className="paper min-w-0 px-4 py-5 sm:px-8 sm:py-7">
      <div className="mb-5 flex gap-3.5">
        <KindIcon type={step.type} size={44} />
        <div>
          <h2>{step.name}</h2>
          <p className="flex flex-wrap items-center gap-x-4">
            <Status status={outcomeOf(step)} />
            {step.taken_port && step.taken_port !== 'out' && (
              <span className="text-ink-soft">
                {t('Continued with “{port}”', { port: portLabel(definition, step.taken_port) })}
              </span>
            )}
          </p>
        </div>
      </div>
      <div className="space-y-8">
        {step.status === 'waiting' && (
          <Notice tone="person">
            <p>
              {t(
                'This step waits for a person. It keeps waiting over restarts and needs no worker.',
              )}{' '}
              {canDecide && step.approval_id && (
                <Link to={`/approvals/${step.approval_id}`}>{t('Open the request')}</Link>
              )}
            </p>
          </Notice>
        )}
        {step.status === 'queued' && step.attempt_count > 0 && step.available_at && (
          <p>
            {t('Attempt {number} starts at {time}.', {
              number: step.attempt_count + 1,
              time: formatClock(step.available_at),
            })}
          </p>
        )}
        {step.error_message && step.status !== 'cancelled' && (
          <Notice tone="bad">{fromServer(step.error_message)}</Notice>
        )}
        {step.output && (
          <div>
            <h3 className="mb-1">{t('Result')}</h3>
            {isAi(step.type) && !confirmed && Object.keys(output).length > 0 && (
              <p className="mb-2 text-ink-soft">
                {rich('{values} come from a model. No person has confirmed them.', {
                  values: <Marked>{t('Marked values')}</Marked>,
                })}
              </p>
            )}
            <Values values={output} proposed={() => isAi(step.type) && !confirmed} />
            {typeof text === 'string' && <DocumentText text={text} />}
          </div>
        )}
        <Attempts step={step} />
      </div>
    </section>
  )
}

export function DocumentText({ text }: { text: string }) {
  return (
    <details className="mt-3">
      <summary className="font-medium">{t('Show the text')}</summary>
      <pre
        tabIndex={0}
        aria-label={t('Text of the document')}
        className="panel mt-3 max-h-96 overflow-auto p-5 font-document text-small whitespace-pre-wrap"
      >
        {text}
      </pre>
    </details>
  )
}

function Attempts({ step }: { step: NodeRun }) {
  if (step.attempts.length === 0) return null
  return (
    <div>
      <h3 className="mb-1">{count(step.attempts.length, 'attempt')}</h3>
      <ul className="divide-y divide-rule border-t border-rule">
        {step.attempts.map((attempt) => (
          <li key={attempt.attempt_number} className="py-3">
            <p className="flex flex-wrap items-center gap-x-4 gap-y-0.5">
              <Status
                status={attempt.outcome}
                label={
                  attempt.outcome === 'waiting' && step.status !== 'waiting'
                    ? t('Asked for approval')
                    : undefined
                }
              />
              <span>
                {t('{time}, took {duration}', {
                  time: formatClock(attempt.started_at),
                  duration: durationBetween(attempt.started_at, attempt.finished_at) ?? '',
                })}
              </span>
              <span className="text-small wrap-anywhere text-ink-soft">
                {t('Worker {id}', { id: attempt.worker_id })}
              </span>
            </p>
            {attempt.error_message && <p className="mt-1">{fromServer(attempt.error_message)}</p>}
            {attempt.ai_calls.map((call, index) => (
              <AiCall key={index} call={call} />
            ))}
          </li>
        ))}
      </ul>
    </div>
  )
}

const CALL_RESULT: Record<string, Text> = {
  valid: 'usable answer',
  invalid: 'answer not usable',
  unavailable: 'no answer',
  timeout: 'too slow',
  too_large: 'document too long',
}

function AiCall({ call }: { call: Schemas['AiCallOut'] }) {
  const result = CALL_RESULT[call.status]
  const tokens = call.input_tokens !== null && call.output_tokens !== null
  return (
    <details className="panel mt-2.5 px-4 py-2.5">
      <summary>
        {call.provider === 'mock'
          ? t('Stored answer for the demo, no model was asked')
          : call.model}
        : {result ? word(result) : call.status}
      </summary>
      <div className="mt-2 space-y-2 text-small">
        <p className="text-ink-soft">
          {t('Prompt {version}, {ms} ms', { version: call.prompt_version, ms: call.duration_ms })}
          {tokens &&
            t(', {read} tokens read, {written} tokens written', {
              read: call.input_tokens ?? 0,
              written: call.output_tokens ?? 0,
            })}
        </p>
        {call.problem && <p>{t('Problem: {text}', { text: fromServer(call.problem) })}</p>}
        {call.raw_response && (
          <pre
            tabIndex={0}
            aria-label={t('Answer of the model')}
            className="max-h-64 overflow-auto font-mono text-tiny whitespace-pre-wrap wrap-anywhere"
          >
            {call.raw_response}
          </pre>
        )}
      </div>
    </details>
  )
}

const EVENT_LABELS: Record<string, Text> = {
  run_started: 'Run started',
  run_succeeded: 'Run finished',
  run_failed: 'Run failed',
  run_cancelled: 'Run cancelled',
  node_started: 'Started@event',
  node_succeeded: 'Succeeded',
  node_failed: 'Failed',
  node_will_retry: 'Failed, will be tried again',
  nodes_skipped: 'Skipped steps on a path that was not taken',
  approval_requested: 'Asked for approval',
  approval_decided: 'Decision recorded',
  late_result_discarded: 'Late result of a replaced worker discarded',
}

function eventLabel(type: string): string {
  const label = EVENT_LABELS[type]
  return label ? word(label) : type
}

function Log({ run, names }: { run: Run; names: Map<string, string> }) {
  const [open, setOpen] = useState(false)
  return (
    <details
      className="mt-12 border-t border-rule pt-5"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="text-[1.5rem] tracking-[-0.014em]">{t('Execution log')}</summary>
      {open && <LogTable run={run} names={names} />}
    </details>
  )
}

function LogTable({ run, names }: { run: Run; names: Map<string, string> }) {
  const events = useRunEvents(run.id, isActive(run.status))
  if (events.isPending) return <Loading what="the log" />
  if (events.isError) return <ErrorNote error={events.error} />
  return (
    <div className="paper mt-4 overflow-x-auto px-4 py-3 sm:px-6">
      <table className="table text-small">
        <thead>
          <tr>
            <th scope="col">{t('Time')}</th>
            <th scope="col">{t('Step')}</th>
            <th scope="col">{t('Event')}</th>
            <th scope="col">{t('Details')}</th>
          </tr>
        </thead>
        <tbody>
          {events.data.map((event) => (
            <tr key={event.id}>
              <td className="whitespace-nowrap">{formatClock(event.at)}</td>
              <td>{names.get(event.node_id ?? '') ?? ''}</td>
              <td className={event.level === 'error' ? 'font-medium text-bad' : ''}>
                {eventLabel(event.event_type)}
              </td>
              <td className="wrap-anywhere text-ink-soft">{describe(event.data, names)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function describe(data: Record<string, unknown>, names: Map<string, string>): string {
  return Object.entries(data)
    .map(([key, value]) => {
      const text = Array.isArray(value)
        ? value.map((item) => names.get(String(item)) ?? String(item)).join(', ')
        : fromServer(String(value))
      return `${humanise(key)}: ${text}`
    })
    .join('; ')
}
