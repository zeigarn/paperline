import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Save, Send } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError, client, fieldErrors, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useApproval } from '../../api/queries'
import { humanise } from '../../format'
import { rich, t } from '../../i18n'
import { ALL_PASSED, fromChecks } from '../../i18n/server'
import { Status } from '../../ui/Status'
import { Marked, Values } from '../../ui/Value'
import { Button, Choice, ErrorNote, Field, Loading, Notice, PageHead, Time } from '../../ui/kit'
import { useNotify } from '../../ui/notices'
import { Lines } from './Lines'
import { placesOf } from './places'
import type { Place } from './places'
import { EarlierApprovals, OtherRequests, runsOf, toConfirm } from './Repeats'

type Approval = Schemas['ApprovalDetail']

export function ApprovalPage() {
  const id = useParams().id ?? ''
  const approval = useApproval(id)
  if (approval.isPending) return <Loading what="the request" />
  if (approval.isError)
    return <ErrorNote error={approval.error} retry={() => void approval.refetch()} />
  return <ApprovalView approval={approval.data} reload={() => void approval.refetch()} />
}

/** Only the sentences of the rules can be in Turkish. A value of a document stays as it is. */
const shown = (field: Approval['fields'][number]) =>
  !field.from_ai &&
  typeof field.value === 'string' &&
  (field.failed_check || field.value === ALL_PASSED)
    ? fromChecks(field.value)
    : field.value

const isPdf = (document: Schemas['DocumentOut']) => document.media_type === 'application/pdf'

function ApprovalView({ approval, reload }: { approval: Approval; reload: () => void }) {
  const open = approval.status === 'pending'
  const area = useRef<HTMLDivElement>(null)
  const { document, document_text: text, fields } = approval
  const proposed = new Set(
    open
      ? fields.filter((field) => field.from_ai && field.value !== null).map((field) => field.key)
      : [],
  )
  // The result of a rule or a branch is not a proposal, but it is only as good as what it looked at.
  const derived = new Set(
    open
      ? fields.filter((field) => field.depends_on_ai && !field.from_ai).map((field) => field.key)
      : [],
  )
  const failed = new Set(fields.filter((field) => field.failed_check).map((field) => field.key))
  // Browsers of phones do not show a PDF inside a page, so the text comes first there.
  const [view, setView] = useState<View>(() =>
    document && isPdf(document) && window.matchMedia('(min-width: 48rem)').matches
      ? 'original'
      : 'text',
  )
  const places = useMemo(() => (text ? placesOf(text, fields) : []), [text, fields])
  const linked = view === 'text' && places.length > 0

  return (
    <>
      <PageHead title={approval.step} dense>
        <p className="flex flex-wrap gap-x-5 gap-y-1">
          <span>
            {rich('{workflow}, started by {name}, {time}', {
              workflow: approval.workflow.name,
              name: approval.started_by.display_name,
              time: <Time value={approval.created_at} />,
            })}
          </span>
          <Link to={`/runs/${approval.run_id}`}>{t('See the run')}</Link>
        </p>
      </PageHead>
      <EarlierApprovals approval={approval} />
      <div
        ref={area}
        className={`relative grid items-start gap-x-20 gap-y-10 ${document ? 'xl:grid-cols-[minmax(0,1fr)_minmax(25rem,30rem)]' : 'max-w-3xl'}`}
      >
        {document && (
          <SourceDocument
            document={document}
            text={text}
            places={places}
            view={view}
            setView={setView}
          />
        )}
        <section aria-labelledby="values" className="order-first min-w-0 xl:order-none">
          <h2 id="values" className="xl:leading-10">
            {t('Values to decide about')}
          </h2>
          {approval.instructions && <p className="mt-1">{approval.instructions}</p>}
          <p className="mt-1.5 text-small text-ink-soft">
            {proposed.size > 0 && (
              <>
                {rich('{values} are proposals of a model.', {
                  values: <Marked>{t('Marked values')}</Marked>,
                })}{' '}
              </>
            )}
            {linked && (
              <span className="max-xl:hidden">
                {t('Lines lead to the same words in the document.')}{' '}
              </span>
            )}
            {document && t('Nobody has checked whether the document itself is right.')}
          </p>
          <div className="mt-3">
            <Values
              dense
              values={Object.fromEntries(fields.map((field) => [field.key, shown(field)]))}
              labels={Object.fromEntries(fields.map((field) => [field.key, field.label]))}
              proposed={(key) => proposed.has(key)}
              wrong={(key) => failed.has(key)}
              note={(key) => (derived.has(key) ? t('Follows from marked values') : undefined)}
            />
          </div>
          <div className="mt-5 space-y-5">
            <OtherRequests approval={approval} />
            {open && (
              <>
                <Consequences title={t('After an approval')} items={approval.consequences} />
                <Consequences
                  title={t('After a rejection')}
                  items={approval.consequences_of_rejection}
                />
              </>
            )}
            {open && !approval.can_decide && (
              <Notice tone="person">
                {t('You started this run, so somebody else has to decide.')}
              </Notice>
            )}
            {!open && <Outcome approval={approval} />}
          </div>
        </section>
        {open && approval.can_decide && (
          <div className={`min-w-0 ${document ? 'xl:col-span-2 xl:-mt-4' : '-mt-4'}`}>
            <Decide approval={approval} reload={reload} wide={document !== null} />
          </div>
        )}
        {document && linked && <Lines area={area} />}
      </div>
    </>
  )
}

/** Nobody should decide without knowing what the workflow can do afterwards. A "no" can do something too. */
function Consequences({ title, items }: { title: string; items: Approval['consequences'] }) {
  return (
    <div>
      <h3>{title}</h3>
      {items.length === 0 && <p className="mt-1">{t('Nothing is saved and nothing is sent.')}</p>}
      <ul className="mt-1 space-y-0.5">
        {items.map((item) => (
          <li key={item.step} className="flex gap-2.5">
            {item.kind === 'webhook' ? (
              <Send size={17} className="mt-1 shrink-0 text-ink-soft" aria-hidden />
            ) : (
              <Save size={17} className="mt-1 shrink-0 text-ink-soft" aria-hidden />
            )}
            <span className="min-w-0 wrap-anywhere">
              {item.kind === 'webhook'
                ? t('“{step}” sends values to {target}', { step: item.step, target: item.target })
                : t('“{step}” saves values in {collection}', {
                    step: item.step,
                    collection: humanise(item.target),
                  })}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Outcome({ approval }: { approval: Approval }) {
  return (
    <div className="panel px-5 py-4">
      <p className="flex flex-wrap items-center gap-x-2">
        <Status status={approval.status} />
        {approval.decided_by && approval.decided_at && (
          <span>
            {rich('by {name}, {time}', {
              name: approval.decided_by.display_name,
              time: <Time value={approval.decided_at} />,
            })}
          </span>
        )}
        <Link to="/approvals" className="ml-auto">
          {t('Open requests')}
        </Link>
      </p>
      {approval.comment && <p className="mt-1.5 whitespace-pre-wrap">{approval.comment}</p>}
      {approval.status === 'cancelled' && (
        <p className="mt-1.5">{t('The run ended before somebody decided.')}</p>
      )}
    </div>
  )
}

/**
 * Below all values, and never fixed to the window: there it would cover some of them, and nobody
 * should approve what they have not seen. Beside a document it is one line, so both fit on a screen.
 */
function Decide({
  approval,
  reload,
  wide,
}: {
  approval: Approval
  reload: () => void
  wide: boolean
}) {
  const [comment, setComment] = useState('')
  const [missing, setMissing] = useState<'reason' | 'repeat' | null>(null)
  const repeats = toConfirm(approval).map((item) => item.approval_id)
  const earlierRuns = runsOf(toConfirm(approval))
  // Belongs to exactly these requests. If another one appears, it has to be confirmed again.
  const [checked, setChecked] = useState('')
  const isChecked = repeats.length > 0 && checked === repeats.join()
  const queries = useQueryClient()
  const notify = useNotify()
  const decide = useMutation({
    mutationFn: (decision: 'approved' | 'rejected') =>
      send(
        client.POST('/api/v1/approvals/{approval_id}/decision', {
          params: { path: { approval_id: approval.id } },
          // The hash belongs to the values on this page. If they were others, the server refuses.
          body: {
            decision,
            comment,
            payload_hash: approval.payload_hash,
            confirmed_repeats: decision === 'approved' && isChecked ? repeats : [],
          },
        }),
      ),
    onSuccess: (result) => {
      queries.setQueryData(['approval', approval.id], result)
      void queries.invalidateQueries({ queryKey: ['approvals'] })
      // Another request for the same case may be open already, and this decision changes its warning.
      void queries.invalidateQueries({
        queryKey: ['approval'],
        predicate: (query) => query.queryKey[1] !== approval.id,
      })
      void queries.invalidateQueries({ queryKey: ['run', approval.run_id] })
      notify(result.status === 'approved' ? t('Approved') : t('Rejected'))
    },
  })
  const approve = () => {
    if (repeats.length > 0 && !(isChecked && comment.trim())) setMissing('repeat')
    else decide.mutate('approved')
  }
  const stale = decide.error instanceof ApiError && decide.error.status === 409

  return (
    <form
      className={`grid gap-x-8 gap-y-3.5 rounded-panel bg-desk-deep p-5 shadow-[inset_0_0_0_1px_var(--color-rule)] ${wide ? 'xl:grid-cols-[minmax(0,1fr)_auto] xl:py-3' : ''}`}
      onSubmit={(event) => event.preventDefault()}
    >
      {decide.isError && (
        <div className={wide ? 'xl:col-span-2' : ''}>
          <ErrorNote error={decide.error} retry={stale ? reload : undefined} />
        </div>
      )}
      {repeats.length > 0 && (
        <div className={wide ? 'xl:col-span-2' : ''}>
          <label className="flex items-start gap-2.5 font-medium">
            <input
              type="checkbox"
              className="mt-0.5 size-4.5 shrink-0"
              checked={isChecked}
              aria-invalid={(missing === 'repeat' && !isChecked) || undefined}
              aria-describedby={missing === 'repeat' && !isChecked ? 'unchecked' : undefined}
              onChange={(event) => setChecked(event.target.checked ? repeats.join() : '')}
            />
            {earlierRuns === 1
              ? t('I have looked at the earlier run, and this has to happen again')
              : t('I have looked at all {number} earlier runs, and this has to happen again', {
                  number: earlierRuns,
                })}
          </label>
          {missing === 'repeat' && !isChecked && (
            <p id="unchecked" className="mt-1 text-small font-medium text-bad">
              {t('Look at the earlier approval first and confirm it here.')}
            </p>
          )}
        </div>
      )}
      <Field
        label={t('Comment')}
        hint={
          repeats.length > 0
            ? t('Needed to approve this again, and to reject it.')
            : t('Needed if you reject the request.')
        }
        error={
          missing === 'reason'
            ? t('Explain why you reject the request.')
            : missing === 'repeat' && !comment.trim()
              ? t('Explain why this is approved again.')
              : fieldErrors(decide.error).comment
        }
      >
        {(props) => (
          <textarea
            {...props}
            className="input field-sizing-content max-h-60 min-h-12!"
            rows={1}
            maxLength={1000}
            value={comment}
            onChange={(event) => {
              setComment(event.target.value)
              if (missing === 'reason') setMissing(null)
            }}
          />
        )}
      </Field>
      <div className="self-start">
        <div className={`flex flex-wrap gap-2 ${wide ? 'xl:mt-7' : ''}`}>
          <Button
            tone="sign"
            className="min-h-12 grow"
            busy={decide.isPending && decide.variables === 'approved'}
            disabled={decide.isPending}
            onClick={approve}
          >
            {t('Approve these values')}
          </Button>
          <Button
            className="min-h-12 px-6"
            busy={decide.isPending && decide.variables === 'rejected'}
            disabled={decide.isPending}
            onClick={() => (comment.trim() ? decide.mutate('rejected') : setMissing('reason'))}
          >
            {t('Reject')}
          </Button>
        </div>
        <p className="mt-1.5 text-small text-ink-soft">
          {t('Your decision covers exactly these values.')}{' '}
          <span title={approval.payload_hash}>
            {t('Fingerprint')}{' '}
            <span className="font-mono">{approval.payload_hash.slice(0, 12)}</span>
          </span>
        </p>
      </div>
    </form>
  )
}

type View = 'original' | 'text'

function SourceDocument({
  document,
  text,
  places,
  view,
  setView,
}: {
  document: Schemas['DocumentOut']
  text: string | null
  places: Place[]
  view: View
  setView: (view: View) => void
}) {
  const url = `/api/v1/documents/${document.id}/content`
  return (
    <section aria-label={t('Document')} className="min-w-0">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-8 gap-y-2">
        <h2 className="min-w-0 wrap-anywhere">{document.filename}</h2>
        <div className="flex items-center gap-7">
          {isPdf(document) && (
            <Choice
              label={t('Show')}
              value={view}
              options={[
                { value: 'original', label: t('Original') },
                { value: 'text', label: t('Text') },
              ]}
              onChange={setView}
            />
          )}
          <a className="button button-quiet px-0!" href={url} download>
            {t('Download')}
          </a>
        </div>
      </div>
      {view === 'original' ? (
        <iframe
          title={t('Original document {filename}', { filename: document.filename })}
          src={`${url}?inline=true#view=FitH&navpanes=0`}
          className="paper block h-[36rem] w-full xl:h-[calc(100dvh-13rem)] xl:min-h-[36rem]"
        />
      ) : (
        <pre
          tabIndex={0}
          data-paper
          aria-label={t('Text of the document')}
          className="paper paper-original max-h-[max(36rem,calc(100dvh-13rem))] overflow-auto px-5 py-6 font-document text-[0.9375rem] leading-[1.6] whitespace-pre-wrap sm:px-11 sm:py-10"
        >
          {text === null ? (
            t('The text is not available.')
          ) : (
            <DocumentWords text={text} places={places} />
          )}
        </pre>
      )}
    </section>
  )
}

/** The text of the document. Where one of the values stands, the words are underlined in yellow. */
function DocumentWords({ text, places }: { text: string; places: Place[] }) {
  const parts: ReactNode[] = []
  let at = 0
  for (const { key, from, to } of places) {
    parts.push(text.slice(at, from))
    parts.push(
      <span key={from} data-place={key} className="place">
        {text.slice(from, to)}
      </span>,
    )
    at = to
  }
  parts.push(text.slice(at))
  return parts
}
