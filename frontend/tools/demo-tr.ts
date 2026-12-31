/**
 * The demo in Turkish: people, the example workflows and ten runs with Turkish names, made through
 * the API like everything a person makes. "paperline seed-demo" makes the same in English. The sample
 * documents are the same, because they are papers of invented Italian suppliers.
 *
 *     node tools/demo-tr.ts http://localhost:8088
 *
 * It needs an empty installation with admin@paperline.example as its only user, whose password is in
 * PAPERLINE_DEMO_PASSWORD ("paperline create-user" makes that user). If PAPERLINE_DEMO_RECEIVER is
 * set, for example to 127.0.0.1:9000, the invoices are also sent to the demo accounting system.
 */
import { readFileSync } from 'node:fs'
import type { Schemas } from '../src/api/client'
import { inTurkish } from '../src/i18n/templates.ts'

const url = (process.argv[2] ?? 'http://localhost:8088').replace(/\/$/, '')
const password = process.env.PAPERLINE_DEMO_PASSWORD
const receiver = process.env.PAPERLINE_DEMO_RECEIVER
const samples = new URL('../../samples/', import.meta.url)

const DOCUMENT_RUNS = [
  ['invoice-approval', 'invoices/invoice-aurora.pdf'],
  ['invoice-approval', 'invoices/invoice-boreal-wrong-total.pdf'],
  ['invoice-approval', 'invoices/invoice-manipulated.pdf'],
  ['invoice-approval', 'invoices/scan-without-text.pdf'],
  ['contract-details', 'contracts/contract-maintenance.pdf'],
  ['contract-details', 'contracts/contract-without-end.pdf'],
] as const

/** Letters of customers, so they stay in their language. The stored answers know these texts. */
const REQUESTS = [
  [
    'Officina Verdi',
    'Hello, since this morning nobody in our office can sign in. The page says that the session has expired, even after we enter the right password. Can you help us today?',
  ],
  [
    'Studio Quercia',
    'Our last invoice contains the premium plan, but we changed to the basic plan in October. Please send a corrected invoice.',
  ],
  [
    'Hotel Miralago',
    'This is the third time I write about the same problem and nobody answers. If this is not solved this week we will cancel the contract.',
  ],
  ['Bilinmeyen gönderen', 'asdf asdf 12345 ???'],
] as const

type Call = <Data>(
  method: string,
  path: string,
  body?: unknown,
  more?: Record<string, string>,
) => Promise<Data>

async function signIn(email: string): Promise<Call> {
  let cookie = ''
  const call: Call = async (method, path, body, more) => {
    const form = body instanceof FormData
    const response = await fetch(`${url}/api/v1${path}`, {
      method,
      headers: {
        origin: url,
        cookie,
        ...(form || body === undefined ? {} : { 'content-type': 'application/json' }),
        ...more,
      },
      body: form ? body : body === undefined ? undefined : JSON.stringify(body),
    })
    if (!response.ok)
      throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`)
    const session = response.headers.getSetCookie().map((item) => item.split(';')[0])
    if (session.length > 0) cookie = session.join('; ')
    return (response.status === 204 ? null : await response.json()) as never
  }
  await call('POST', '/auth/login', { email, password })
  return call
}

/** The example ends with a record. This adds the step that tells the accounting system. */
function sendAfterSaving(graph: Schemas['Graph'], destination: string): Schemas['Graph'] {
  const nodes = graph.nodes ?? []
  const save = nodes.find((node) => node.type === 'record.save')
  if (!save) return graph
  const { x, y } = save.position ?? { x: 0, y: 0 }
  const send = {
    id: 'send',
    type: 'webhook.send',
    name: 'Muhasebeye gönder',
    config: { destination_id: destination, data: save.config?.data },
    position: { x, y: y + 165 },
  }
  return {
    ...graph,
    nodes: [...nodes, send],
    edges: [...(graph.edges ?? []), { source: save.id, port: 'out', target: send.id }],
  }
}

if (!password) throw new Error('Set PAPERLINE_DEMO_PASSWORD first.')
const admin = await signIn('admin@paperline.example')
if ((await admin<unknown[]>('GET', '/workflows')).length > 0)
  throw new Error('There are already workflows. Nothing was changed.')

for (const [name, role] of [
  ['Okan Operatör', 'operator'],
  ['Oya Onay', 'approver'],
])
  await admin('POST', '/users', {
    email: `${role}@paperline.example`,
    display_name: name,
    password,
    roles: [role],
  })

const destination = receiver
  ? await admin<Schemas['DestinationOut']>('POST', '/destinations', {
      name: 'Demo muhasebe',
      url: `http://${receiver}/invoices`,
      secret_name: 'WEBHOOK_SECRET_DEMO',
    })
  : null

const workflows: Record<string, string> = {}
for (const template of await admin<Schemas['Template'][]>('GET', '/workflow-templates')) {
  const { key, name, description, graph } = inTurkish(template)
  const workflow = await admin<Schemas['WorkflowOut']>('POST', '/workflows', {
    name,
    description,
    graph:
      destination && key === 'invoice-approval' ? sendAfterSaving(graph, destination.id) : graph,
  })
  const { revision } = await admin<Schemas['DraftOut']>('GET', `/workflows/${workflow.id}/draft`)
  await admin('POST', `/workflows/${workflow.id}/versions`, { revision, note: 'Örnek iş akışı' })
  workflows[key] = workflow.id
}

const operator = await signIn('operator@paperline.example')
const start = (key: string, body: object) =>
  operator('POST', `/workflows/${workflows[key] ?? ''}/runs`, body, {
    'idempotency-key': crypto.randomUUID(),
  })
for (const [key, path] of DOCUMENT_RUNS) {
  const form = new FormData()
  const file = new Blob([readFileSync(new URL(path, samples))], { type: 'application/pdf' })
  form.append('file', file, path.split('/')[1])
  const document = await operator<Schemas['DocumentOut']>('POST', '/documents', form)
  await start(key, { input: {}, document_id: document.id })
}
for (const [customer, message] of REQUESTS)
  await start('support-triage', { input: { customer, message } })

console.log('Added two people, three workflows and ten runs.')
