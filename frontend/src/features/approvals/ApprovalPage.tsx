import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Save, Send } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError, client, fieldErrors, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useApproval } from '../../api/queries'
import { humanise } from '../../format'
import { Status } from '../../ui/Status'
import { Marked, Values } from '../../ui/Value'
import { Button, Choice, ErrorNote, Field, Loading, Notice, PageHead, Time } from '../../ui/kit'
import { useNotify } from '../../ui/notices'

type Approval = Schemas['ApprovalDetail']

export function ApprovalPage() {
  const id = useParams().id ?? ''
  const approval = useApproval(id)
  if (approval.isPending) return <Loading what="the request" />
  if (approval.isError)
    return <ErrorNote error={approval.error} retry={() => void approval.refetch()} />
  return <ApprovalView approval={approval.data} reload={() => void approval.refetch()} />
}

function ApprovalView({ approval, reload }: { approval: Approval; reload: () => void }) {
  const open = approval.status === 'pending'
  const proposed = new Set(
    open
      ? approval.fields.filter((field) => field.from_ai && field.value !== null).map((f) => f.key)
      : [],
  )
  return (
    <>
      <PageHead title={approval.step}>
        <p className="flex flex-wrap gap-x-5 gap-y-1">
          <span>
            {approval.workflow.name}, started by {approval.started_by.display_name},{' '}
            <Time value={approval.created_at} />
          </span>
          <Link to={`/runs/${approval.run_id}`}>See the run</Link>
        </p>
      </PageHead>
      <div
        className={`grid items-start gap-x-10 gap-y-8 ${approval.document ? 'xl:grid-cols-[minmax(0,1fr)_minmax(24rem,31rem)]' : 'max-w-3xl'}`}
      >
        {approval.document && (
          <SourceDocument document={approval.document} text={approval.document_text} />
        )}
        <section aria-labelledby="values" className="min-w-0 order-first xl:order-none">
          <h2 id="values">Values to decide about</h2>
          {approval.instructions && <p className="mt-1">{approval.instructions}</p>}
          {proposed.size > 0 && (
            <p className="mt-1 text-ink-soft">
              <Marked>Marked values</Marked> are proposals of a model.
            </p>
          )}
          <div className="mt-3 border-t border-rule">
            <Values
              values={Object.fromEntries(approval.fields.map((field) => [field.key, field.value]))}
              labels={Object.fromEntries(approval.fields.map((field) => [field.key, field.label]))}
              proposed={(key) => proposed.has(key)}
            />
          </div>
          <div className="mt-6 space-y-5">
            {open && approval.consequences.length > 0 && (
              <Consequences items={approval.consequences} />
            )}
            {open && approval.can_decide && <Decide approval={approval} reload={reload} />}
            {open && !approval.can_decide && (
              <Notice tone="person">You started this run, so somebody else has to decide.</Notice>
            )}
            {!open && <Outcome approval={approval} />}
          </div>
        </section>
      </div>
    </>
  )
}

/** Nobody should approve without knowing what happens with the values afterwards. */
function Consequences({ items }: { items: Approval['consequences'] }) {
  return (
    <div>
      <h3>After the approval</h3>
      <ul className="mt-2 space-y-2">
        {items.map((item) => (
          <li key={item.step} className="flex gap-2.5">
            {item.kind === 'webhook' ? (
              <Send size={17} className="mt-0.5 shrink-0 text-stamp" aria-hidden />
            ) : (
              <Save size={17} className="mt-0.5 shrink-0 text-stamp" aria-hidden />
            )}
            <span className="min-w-0 wrap-anywhere">
              {item.kind === 'webhook'
                ? `“${item.step}” sends values to ${item.target}`
                : `“${item.step}” saves values in ${humanise(item.target)}`}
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
            by {approval.decided_by.display_name}, <Time value={approval.decided_at} />
          </span>
        )}
      </p>
      {approval.comment && <p className="mt-1.5 whitespace-pre-wrap">{approval.comment}</p>}
      {approval.status === 'cancelled' && (
        <p className="mt-1.5">The run ended before somebody decided.</p>
      )}
    </div>
  )
}

function Decide({ approval, reload }: { approval: Approval; reload: () => void }) {
  const [comment, setComment] = useState('')
  const [missing, setMissing] = useState(false)
  const queries = useQueryClient()
  const notify = useNotify()
  const decide = useMutation({
    mutationFn: (decision: 'approved' | 'rejected') =>
      send(
        client.POST('/api/v1/approvals/{approval_id}/decision', {
          params: { path: { approval_id: approval.id } },
          // The hash belongs to the values on this page. If they were others, the server refuses.
          body: { decision, comment, payload_hash: approval.payload_hash },
        }),
      ),
    onSuccess: (result) => {
      queries.setQueryData(['approval', approval.id], result)
      void queries.invalidateQueries({ queryKey: ['approvals'] })
      void queries.invalidateQueries({ queryKey: ['run', approval.run_id] })
      notify(result.status === 'approved' ? 'Approved' : 'Rejected')
    },
  })
  const stale = decide.error instanceof ApiError && decide.error.status === 409

  return (
    <form
      className="space-y-4 rounded-panel bg-person-pale/60 p-5"
      onSubmit={(event) => event.preventDefault()}
    >
      {decide.isError && <ErrorNote error={decide.error} retry={stale ? reload : undefined} />}
      <Field
        label="Comment"
        hint="Needed if you reject the request."
        error={missing ? 'Explain why you reject the request.' : fieldErrors(decide.error).comment}
      >
        {(props) => (
          <textarea
            {...props}
            className="input"
            rows={2}
            maxLength={1000}
            value={comment}
            onChange={(event) => {
              setComment(event.target.value)
              setMissing(false)
            }}
          />
        )}
      </Field>
      <div className="flex flex-wrap gap-2">
        <Button
          tone="primary"
          className="grow"
          busy={decide.isPending && decide.variables === 'approved'}
          disabled={decide.isPending}
          onClick={() => decide.mutate('approved')}
        >
          Approve these values
        </Button>
        <Button
          tone="danger"
          busy={decide.isPending && decide.variables === 'rejected'}
          disabled={decide.isPending}
          onClick={() => (comment.trim() ? decide.mutate('rejected') : setMissing(true))}
        >
          Reject
        </Button>
      </div>
      <p className="text-small text-ink-soft">
        Your decision covers exactly these values.{' '}
        <span title={approval.payload_hash}>
          Fingerprint <span className="font-mono">{approval.payload_hash.slice(0, 12)}</span>
        </span>
      </p>
    </form>
  )
}

function SourceDocument({
  document,
  text,
}: {
  document: Schemas['DocumentOut']
  text: string | null
}) {
  const isPdf = document.media_type === 'application/pdf'
  // Browsers of phones do not show a PDF inside a page, so the text comes first there.
  const [view, setView] = useState<'original' | 'text'>(() =>
    isPdf && window.matchMedia('(min-width: 48rem)').matches ? 'original' : 'text',
  )
  const url = `/api/v1/documents/${document.id}/content`
  return (
    <section aria-label="Document" className="min-w-0">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="min-w-0 wrap-anywhere">{document.filename}</h2>
        <div className="flex gap-2">
          {isPdf && (
            <Choice
              label="Show"
              value={view}
              options={[
                { value: 'original', label: 'Original' },
                { value: 'text', label: 'Text' },
              ]}
              onChange={setView}
            />
          )}
          <a className="button" href={url} download>
            Download
          </a>
        </div>
      </div>
      {view === 'original' ? (
        <iframe
          title={`Original document ${document.filename}`}
          src={`${url}?inline=true#view=FitH&navpanes=0`}
          className="block h-[34rem] w-full rounded-panel bg-well xl:h-[calc(100dvh-14rem)]"
        />
      ) : (
        <pre
          tabIndex={0}
          aria-label="Text of the document"
          className="panel max-h-[calc(100dvh-14rem)] overflow-auto p-6 font-sans whitespace-pre-wrap"
        >
          {text ?? 'The text is not available.'}
        </pre>
      )}
    </section>
  )
}
