# Database

PostgreSQL 18 holds everything except the uploaded files: the workflows, the state of every run, the
queue, the sessions and the audit log. The schema is created by the migrations in
[`backend/migrations`](../backend/migrations/versions). A test checks that the migrations and the
models describe the same schema.

## Diagram

This diagram is generated from the models with `python tools/draw_schema.py`. CI fails if it is not
up to date.

<!-- diagram: begin -->

```mermaid
erDiagram
  node_attempts ||--o{ ai_calls : "node_attempt_id"
  users |o--o{ approval_requests : "decided_by"
  node_runs ||--o| approval_requests : "node_run_id"
  users |o--o{ audit_events : "actor_id"
  users ||--o{ documents : "uploaded_by"
  node_runs ||--o{ node_attempts : "node_run_id"
  workflow_runs ||--o{ node_runs : "run_id"
  node_runs ||--o| records : "node_run_id"
  node_runs |o--o{ run_events : "node_run_id"
  workflow_runs ||--o{ run_events : "run_id"
  users ||--o{ sessions : "user_id"
  users ||--o{ user_roles : "user_id"
  users ||--o{ webhook_destinations : "created_by"
  documents |o--o{ workflow_runs : "document_id"
  workflow_runs |o--o{ workflow_runs : "rerun_of_id"
  users ||--o{ workflow_runs : "started_by"
  workflow_versions ||--o{ workflow_runs : "workflow_version_id"
  users ||--o{ workflow_versions : "published_by"
  workflows ||--o{ workflow_versions : "workflow_id"
  users ||--o{ workflows : "created_by"
  ai_calls {
     uuid node_attempt_id FK
     int position
     text provider
     text model
     text prompt_version
     text status
     text raw_response "can be empty"
     text problem "can be empty"
     int duration_ms
     int input_tokens "can be empty"
     int output_tokens "can be empty"
     uuid id PK
     timestamptz created_at
  }
  approval_requests {
     uuid node_run_id FK, UK
     text status
     text instructions
     text payload
     bytea payload_hash
     bool allow_self_approval
     uuid decided_by FK "can be empty"
     timestamptz decided_at "can be empty"
     text comment
     bytea case_key "can be empty"
     uuid id PK
     timestamptz created_at
  }
  audit_events {
     bigint id PK
     uuid actor_id FK "can be empty"
     text action
     text target_type
     uuid target_id "can be empty"
     jsonb details
     text request_id "can be empty"
     timestamptz created_at
  }
  documents {
     uuid uploaded_by FK
     text filename
     text storage_key UK
     text media_type
     bigint size_bytes
     bytea sha256
     uuid id PK
     timestamptz created_at
  }
  login_throttles {
     bytea key PK
     int failures
     timestamptz blocked_until "can be empty"
     timestamptz updated_at
  }
  node_attempts {
     uuid node_run_id FK
     int attempt_number
     text worker_id
     text outcome
     text error_code "can be empty"
     text error_message "can be empty"
     timestamptz started_at
     timestamptz finished_at "can be empty"
     uuid id PK
  }
  node_runs {
     uuid run_id FK
     text node_id
     text node_type
     text status
     text taken_port "can be empty"
     jsonb output "can be empty"
     text error_code "can be empty"
     text error_message "can be empty"
     int attempt_count
     int max_attempts
     int timeout_seconds
     timestamptz available_at "can be empty"
     uuid lease_token "can be empty"
     text lease_owner "can be empty"
     timestamptz lease_expires_at "can be empty"
     timestamptz started_at "can be empty"
     timestamptz finished_at "can be empty"
     uuid id PK
  }
  records {
     uuid node_run_id FK, UK
     text collection
     jsonb data
     uuid id PK
     timestamptz created_at
  }
  run_events {
     bigint id PK
     uuid run_id FK
     uuid node_run_id FK "can be empty"
     text level
     text event_type
     jsonb data
     timestamptz created_at
  }
  sessions {
     uuid user_id FK
     bytea token_hash UK
     timestamptz expires_at
     timestamptz revoked_at "can be empty"
     uuid id PK
     timestamptz created_at
  }
  user_roles {
     uuid user_id PK, FK
     text role PK
  }
  users {
     text email
     text display_name
     text password_hash
     bool is_active
     uuid id PK
     timestamptz created_at
  }
  webhook_destinations {
     text name UK
     text url
     text secret_name "can be empty"
     bool is_active
     uuid created_by FK
     uuid id PK
     timestamptz created_at
  }
  workers {
     text id PK
     timestamptz started_at
     timestamptz last_seen_at
     text version
     text ai_provider
     text ai_model
     bool ai_available
     text ai_detail
  }
  workflow_runs {
     uuid workflow_id FK
     uuid workflow_version_id FK
     text status
     jsonb input
     uuid document_id FK "can be empty"
     uuid started_by FK
     text idempotency_key
     bytea request_hash
     uuid rerun_of_id FK "can be empty"
     timestamptz finished_at "can be empty"
     text error_code "can be empty"
     text error_message "can be empty"
     text error_node_id "can be empty"
     uuid id PK
     timestamptz created_at
  }
  workflow_versions {
     uuid workflow_id FK
     int version_number
     jsonb graph
     text note
     uuid published_by FK
     uuid id PK
     timestamptz created_at
  }
  workflows {
     text name
     text description
     jsonb draft_graph
     int draft_revision
     uuid created_by FK
     timestamptz updated_at
     timestamptz archived_at "can be empty"
     uuid id PK
     timestamptz created_at
  }
```

<!-- diagram: end -->

`webhook_destinations` is referenced by its ID inside the graph of a workflow, so there is no
foreign key. `workers` and `login_throttles` stand alone.

## Rules that the database enforces

The application checks these rules too. The database makes sure that a defect in the application
cannot break them.

| Rule | How |
| --- | --- |
| A published version never changes | A trigger refuses `UPDATE` and `DELETE` |
| The execution log and the audit log only grow | The same trigger |
| The address of a webhook destination never changes | A trigger refuses a new value |
| A run cannot point to a version of another workflow | Composite foreign key `(workflow_id, workflow_version_id)` |
| The same request creates one run | Unique `(workflow_id, started_by, idempotency_key)` |
| A step exists once in a run | Unique `(run_id, node_id)` |
| A lease exists exactly while a step is running | Check constraint |
| A finished run or attempt has an end time | Check constraint |
| A decision always has a person and a time | Check constraint |
| The hash of an approval belongs to its text | Check constraint that calculates the SHA-256 again |
| A step saves at most one record | Unique `records.node_run_id` |

## Choices worth explaining

**The graph is JSON and not tables.** It is always read and written as a whole, it is immutable after
publication, and no query needs a single connection of it. The execution data is relational, because
its rows are locked, counted and constrained one by one.

**A step of a run is also the entry in the queue.** There is no separate table for jobs, so "the step
is running" and "the job is taken" cannot contradict each other. Two partial indexes keep the queue
fast while the history grows: `(available_at, id)` for queued steps and `(lease_expires_at)` for
running ones.

**Keys are UUID version 7.** They are created by the database and grow with time, so new rows are
added at the end of an index and lists can use the key as the cursor of a page.

**The payload of an approval is text.** `jsonb` does not keep the original bytes, and the hash has to
cover exactly the bytes that the person decided about.

**All times come from the clock of the database.** The clocks of the workers can differ, and a lease
would then end at different times for different processes.
