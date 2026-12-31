import type { Schemas } from '../src/api/client'
import { person } from './app'

const at = '2026-12-01T09:00:00Z'
const later = '2026-12-01T09:00:02Z'

export const graph: Schemas['Graph'] = {
  schema_version: 1,
  nodes: [
    {
      id: 'start',
      type: 'trigger.manual',
      name: 'Request',
      config: {
        fields: [
          { key: 'message', label: 'Message', type: 'text', multiline: true, example: 'Hello' },
          { key: 'amount', label: 'Amount', type: 'decimal', required: false },
        ],
      },
    },
    {
      id: 'topic',
      type: 'ai.classify',
      name: 'Find the topic',
      config: { text: { $ref: 'nodes.start.output.message' }, labels: [] },
    },
    { id: 'person', type: 'approval', name: 'Confirm the topic', config: { fields: [] } },
  ],
  edges: [
    { source: 'start', port: 'out', target: 'topic' },
    { source: 'topic', port: 'out', target: 'person' },
  ],
}

export const workflow: Schemas['WorkflowOut'] = {
  id: 'w1',
  name: 'Support',
  description: 'Sorts requests.',
  latest_version: 1,
  has_unpublished_changes: false,
  trigger: 'trigger.manual',
  last_run: null,
  updated_at: at,
  archived: false,
}

export const version: Schemas['VersionDetail'] = {
  id: 'v1',
  version_number: 1,
  note: 'First version',
  published_by: person,
  created_at: at,
  graph,
}

export const step = (values: Partial<Schemas['NodeRunOut']>): Schemas['NodeRunOut'] => ({
  node_id: 'start',
  name: 'Request',
  type: 'trigger.manual',
  status: 'succeeded',
  taken_port: 'out',
  output: {},
  error_code: null,
  error_message: null,
  attempt_count: 1,
  max_attempts: 1,
  available_at: at,
  started_at: at,
  finished_at: later,
  attempts: [],
  approval_id: null,
  ...values,
})

export const attempt = (values: Partial<Schemas['AttemptOut']>): Schemas['AttemptOut'] => ({
  attempt_number: 1,
  outcome: 'succeeded',
  worker_id: 'worker-a',
  started_at: at,
  finished_at: later,
  error_code: null,
  error_message: null,
  ai_calls: [],
  ...values,
})

export const run = (values: Partial<Schemas['RunDetail']> = {}): Schemas['RunDetail'] => ({
  id: 'r1',
  workflow: { id: 'w1', name: 'Support' },
  version_number: 1,
  status: 'succeeded',
  started_by: person,
  created_at: at,
  finished_at: later,
  error_code: null,
  error_message: null,
  error_node_id: null,
  input: {},
  document: null,
  same_document: [],
  rerun_of_id: null,
  graph,
  nodes: [step({})],
  ...values,
})

export const shown = (values: Partial<Schemas['ShownValue']>): Schemas['ShownValue'] => ({
  key: 'value',
  label: 'Value',
  value: '',
  from_ai: false,
  depends_on_ai: values.from_ai ?? false,
  failed_check: false,
  ...values,
})

/** An earlier request that was approved and had an effect. */
export const similar = (
  values: Partial<Schemas['SimilarRequest']> = {},
): Schemas['SimilarRequest'] => ({
  approval_id: 'a0',
  run_id: 'r0',
  workflow: 'Invoices',
  status: 'approved',
  created_at: at,
  decided_by: { id: 'u3', display_name: 'Sam Example' },
  decided_at: later,
  same_document: false,
  same_values: true,
  effects: ['saved', 'sent'],
  needs_confirmation: true,
  ...values,
})

export const approval = (
  values: Partial<Schemas['ApprovalDetail']> = {},
): Schemas['ApprovalDetail'] => ({
  id: 'a1',
  status: 'pending',
  step: 'Confirm the topic',
  workflow: { id: 'w1', name: 'Support' },
  run_id: 'r1',
  started_by: person,
  created_at: at,
  decided_by: null,
  decided_at: null,
  can_decide: true,
  instructions: 'Read the message first.',
  comment: '',
  fields: [
    shown({ key: 'message', label: 'Message', value: 'The door is broken' }),
    shown({ key: 'topic', label: 'Proposed topic', value: 'repairs', from_ai: true }),
    shown({ key: 'reason', label: 'Reason', value: null, from_ai: true }),
  ],
  consequences: [{ step: 'Tell accounting', kind: 'webhook', target: 'Books, https://a.test' }],
  consequences_of_rejection: [],
  similar: [],
  unique_by: [],
  compared: null,
  payload_hash: 'f'.repeat(64),
  document: null,
  document_text: null,
  ...values,
})

const none = { succeeded: 0, failed: 0, cancelled: 0, open: 0 }

export const overview = (values: Partial<Schemas['Overview']> = {}): Schemas['Overview'] => ({
  now: { running: 0, waiting: 2 },
  days: [
    { ...none, day: '2026-11-29' },
    { ...none, day: '2026-11-30', succeeded: 12, failed: 1 },
    { ...none, day: '2026-12-01', succeeded: 3, open: 2 },
  ],
  processing: { count: 15, median_seconds: 2.1, p95_seconds: 9.4 },
  waiting: { count: 0, median_seconds: null, p95_seconds: null },
  decisions: { approved: 0, rejected: 0 },
  ...values,
})

export const stepNumbers: Schemas['StepNumbers'] = {
  workflow_id: 'w1',
  workflow_name: 'Support',
  node_id: 'topic',
  name: 'Find the topic',
  type: 'ai.classify',
  finished: 16,
  failed: 1,
  retried: 2,
  most_common_error: 'AI_TIMEOUT',
  durations: { count: 15, median_seconds: 1.9, p95_seconds: 8.8 },
}

export const user = (values: Partial<Schemas['UserOut']> = {}): Schemas['UserOut'] => ({
  id: 'u2',
  email: 'sam@example.test',
  display_name: 'Sam Example',
  roles: ['operator'],
  is_active: true,
  created_at: at,
  ...values,
})

export const destination: Schemas['DestinationOut'] = {
  id: 'd1',
  name: 'Accounting',
  origin: 'https://accounting.example.test',
  secret_name: 'WEBHOOK_SECRET_ACCOUNTING',
  is_active: true,
  created_at: at,
}

export const worker = (values: Partial<Schemas['WorkerOut']> = {}): Schemas['WorkerOut'] => ({
  id: 'worker-a',
  version: '1.0.0',
  started_at: at,
  last_seen_at: later,
  is_alive: true,
  is_busy: false,
  ai_provider: 'ollama',
  ai_model: 'qwen3:4b',
  ai_available: true,
  ai_detail: 'The model qwen3:4b is ready.',
  ...values,
})

export const system = (values: Partial<Schemas['SystemStatus']> = {}): Schemas['SystemStatus'] => ({
  version: '1.0.0',
  database_version: '18.1',
  schema_revision: '0007',
  workers: [worker()],
  queue: { due: 0, oldest_due_seconds: null, delayed: 0, running: 0 },
  storage: { documents: 4, bytes: 8000 },
  private_webhook_hosts: [],
  ...values,
})

export const auditEvent = (values: Partial<Schemas['AuditOut']>): Schemas['AuditOut'] => ({
  id: 1,
  at,
  actor: person,
  action: 'user.signed_in',
  target_type: 'user',
  target_id: 'u1',
  target_name: person.display_name,
  run_id: null,
  details: {},
  ...values,
})
