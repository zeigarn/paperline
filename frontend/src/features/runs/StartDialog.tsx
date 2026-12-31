import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { client, fieldErrors, send } from '../../api/client'
import type { Schemas } from '../../api/client'
import { useVersion } from '../../api/queries'
import { Button, Dialog, ErrorNote, Field, Loading } from '../../ui/kit'
import { useNotify } from '../../ui/notices'
import type { InputField } from '../../workflow/config'
import { isTrigger } from '../../workflow/nodeTypes'

type InputValue = string | boolean | null

export function StartDialog({
  workflow,
  onClose,
}: {
  workflow: Schemas['WorkflowOut']
  onClose: () => void
}) {
  const version = useVersion(workflow.id, workflow.latest_version)
  return (
    <Dialog title={`Start “${workflow.name}”`} onClose={onClose}>
      {version.isError ? (
        <ErrorNote error={version.error} />
      ) : version.isPending ? (
        <Loading what="the form" />
      ) : (
        <StartForm workflowId={workflow.id} graph={version.data.graph} onClose={onClose} />
      )}
    </Dialog>
  )
}

function StartForm({
  workflowId,
  graph,
  onClose,
}: {
  workflowId: string
  graph: Schemas['Graph']
  onClose: () => void
}) {
  const trigger = graph.nodes?.find((node) => isTrigger(node.type))
  const needsDocument = trigger?.type === 'trigger.document'
  const fields = needsDocument ? [] : ((trigger?.config?.fields ?? []) as unknown as InputField[])
  const [values, setValues] = useState<Record<string, InputValue>>(() =>
    Object.fromEntries(fields.map((field) => [field.key, field.type === 'boolean' ? false : ''])),
  )
  const [file, setFile] = useState<File | null>(null)
  // The key belongs to this form. Sending it twice cannot start two runs.
  const [key] = useState(() => crypto.randomUUID())
  // Kept for another try after a lost answer: with a second upload, it would be another request.
  const uploaded = useRef<{ file: File; id: string } | null>(null)
  const navigate = useNavigate()
  const notify = useNotify()
  const queries = useQueryClient()

  const start = useMutation({
    mutationFn: async () => {
      let documentId: string | null = null
      if (needsDocument && file) {
        if (uploaded.current?.file !== file) {
          const document = await send(
            client.POST('/api/v1/documents', {
              body: { file: '' },
              bodySerializer: () => {
                const form = new FormData()
                form.append('file', file)
                return form
              },
            }),
          )
          uploaded.current = { file, id: document.id }
        }
        documentId = uploaded.current.id
      }
      const input = Object.fromEntries(
        Object.entries(values).map(([name, value]) => [name, value === '' ? null : value]),
      )
      return send(
        client.POST('/api/v1/workflows/{workflow_id}/runs', {
          params: { path: { workflow_id: workflowId }, header: { 'idempotency-key': key } },
          body: { input, document_id: documentId },
        }),
      )
    },
    onSuccess: (run) => {
      notify('Run started')
      void queries.invalidateQueries({ queryKey: ['runs'] })
      void navigate(`/runs/${run.id}`)
    },
  })
  const errors = fieldErrors(start.error)
  const examples = fields.filter((field) => field.example)
  const known = Object.keys(errors).some((path) => /^(input\.|document_id)/.test(path))

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault()
        start.mutate()
      }}
    >
      {start.isError && !known && <ErrorNote error={start.error} />}
      {needsDocument && (
        <Field
          label="Document"
          hint="A PDF with a text layer, or a text file. At most 10 MB."
          error={errors.document_id}
        >
          {(props) => (
            <input
              {...props}
              type="file"
              required
              accept=".pdf,.txt,application/pdf,text/plain"
              className="input"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          )}
        </Field>
      )}
      {fields.map((field) => (
        <InputControl
          key={field.key}
          field={field}
          value={values[field.key] ?? ''}
          error={errors[`input.${field.key}`]}
          change={(value) => setValues((current) => ({ ...current, [field.key]: value }))}
        />
      ))}
      {!needsDocument && fields.length === 0 && <p>This workflow needs no input.</p>}
      <div className="flex flex-wrap justify-end gap-2 pt-1">
        {examples.length > 0 && (
          <Button
            tone="quiet"
            className="mr-auto"
            onClick={() =>
              setValues((current) => ({
                ...current,
                ...Object.fromEntries(examples.map((field) => [field.key, field.example ?? ''])),
              }))
            }
          >
            Fill in the example
          </Button>
        )}
        <Button onClick={onClose}>Close</Button>
        <Button type="submit" tone="primary" busy={start.isPending}>
          Start run
        </Button>
      </div>
    </form>
  )
}

function InputControl({
  field,
  value,
  error,
  change,
}: {
  field: InputField
  value: InputValue
  error: string | undefined
  change: (value: InputValue) => void
}) {
  if (field.type === 'boolean')
    return (
      <label className="flex items-center gap-2.5 font-medium">
        <input
          type="checkbox"
          className="size-4.5"
          checked={value === true}
          onChange={(event) => change(event.target.checked)}
        />
        {field.label}
      </label>
    )
  const text = typeof value === 'string' ? value : ''
  return (
    <Field label={field.label} optional={field.required === false} error={error}>
      {(props) =>
        field.multiline ? (
          <textarea
            {...props}
            className="input"
            rows={5}
            required={field.required !== false}
            value={text}
            onChange={(event) => change(event.target.value)}
          />
        ) : (
          <input
            {...props}
            className="input"
            type={field.type === 'date' ? 'date' : 'text'}
            inputMode={field.type === 'decimal' ? 'decimal' : undefined}
            required={field.required !== false}
            value={text}
            onChange={(event) => change(event.target.value)}
          />
        )
      }
    </Field>
  )
}
