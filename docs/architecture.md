# Architecture

Paperline has one database, one backend package and one web interface. The API and the workers are
the same package with two start commands. They never call each other. They share only PostgreSQL and
the folder with the documents, so each of them can stop and start at any time.

```mermaid
flowchart TB
  browser["Browser<br/>React, TypeScript"]

  subgraph host["Docker Compose"]
    web["web<br/>nginx: static files, /api"]
    api["api<br/>FastAPI"]
    worker["worker, 1 to n processes<br/>execution engine"]
    db[("PostgreSQL<br/>workflows, runs, queue, audit")]
    files[("documents")]
  end

  ollama["Ollama on your own hardware<br/>or stored answers"]
  other["Registered webhook<br/>destinations"]

  browser -->|"session cookie"| web
  web --> api
  api -->|"start runs, record decisions"| db
  api -->|"store uploads"| files
  worker -->|"take, renew, complete"| db
  worker -->|"read in a child process"| files
  worker -->|"document and schema"| ollama
  worker -->|"approved values, signed"| other
```

Only `web` has a port outside the container network.

## The way of one invoice

```mermaid
sequenceDiagram
  autonumber
  actor O as Operator
  participant A as API
  participant D as PostgreSQL
  participant W as Worker
  participant M as Model
  actor P as Approver
  participant B as Accounting

  O->>A: upload the PDF, start the workflow
  A->>D: run and first steps, one transaction
  W->>D: take the due step, with a lease
  W->>W: read the PDF in a child process
  W->>D: store the text, plan the next step
  W->>M: document and JSON Schema
  M-->>W: proposed values
  W->>D: store the checked answer
  W->>D: check the rules, create the approval request
  Note over D: The run waits. No worker is needed.
  P->>A: approve exactly these values (hash)
  A->>D: decision and next steps, one transaction
  W->>D: save the record
  W->>B: the approved values, signed, with a stable ID
  W->>D: done
```

## Layers of the backend

| Package | Content | Knows |
| --- | --- | --- |
| `domain` | Graph, validation, planner, rules, conditions. Pure functions without input or output | nothing else |
| `engine` | Taking work, leases, results, retries, recovery | `domain`, `persistence` |
| `nodes` | What each type of step does | `engine`, `ai`, `security` |
| `ai` | The interface to a model, Ollama, stored answers, prompts | `domain` |
| `persistence` | Tables and sessions | `domain` |
| `security` | Passwords, sessions, permissions, file checks, outgoing requests, signatures | `persistence` |
| `api` | Routes, request and response models, errors | all above |

`import-linter` checks the important directions in CI: the domain knows nothing about the database
or the web, the engine knows nothing about the API, and the AI providers know neither the engine nor
the database. That is why the difficult logic can be tested with thousands of random graphs without
a database.

## The web interface

Server state is in TanStack Query. There is no other global state. The types of all requests and
answers are generated from the OpenAPI description, and CI fails if they are not up to date.

The editor changes a graph with pure functions
([`edit.ts`](../frontend/src/workflow/edit.ts)). The picture and the list show the same graph, and
everything that can be done in the picture can also be done with the forms. That makes it usable
with a keyboard and on a phone. The editor is a chunk of its own: nobody has to load it to approve
an invoice.

Active runs are asked for every two seconds. See [ADR 5](adr/0005-processes-instead-of-async.md) and
[ADR 9](adr/0009-polling-in-the-browser.md) for the reasons.

## Where to start reading

| Question | File |
| --- | --- |
| What happens after a step has finished? | [`domain/planner.py`](../backend/src/paperline/domain/planner.py) |
| How does a worker take a step? | [`engine/queue.py`](../backend/src/paperline/engine/queue.py) |
| How is a result stored? | [`engine/transitions.py`](../backend/src/paperline/engine/transitions.py) |
| When is a workflow refused? | [`domain/validation.py`](../backend/src/paperline/domain/validation.py) |
| How is an outgoing request protected? | [`security/outbound.py`](../backend/src/paperline/security/outbound.py) |
| What happens if a worker is killed? | [`tests/integration/test_crashes.py`](../backend/tests/integration/test_crashes.py) |
