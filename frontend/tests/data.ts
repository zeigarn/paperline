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
  rerun_of_id: null,
  graph,
  nodes: [step({})],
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
    { key: 'message', label: 'Message', value: 'The door is broken', from_ai: false },
    { key: 'topic', label: 'Proposed topic', value: 'repairs', from_ai: true },
    { key: 'reason', label: 'Reason', value: null, from_ai: true },
  ],
  consequences: [{ step: 'Tell accounting', kind: 'webhook', target: 'Books, https://a.test' }],
  payload_hash: 'f'.repeat(64),
  document: null,
  document_text: null,
  ...values,
})
