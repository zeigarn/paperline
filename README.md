# Paperline

**Document workflows in which a model proposes, rules check and a person decides.**

[![CI](https://github.com/zeigarn/paperline/actions/workflows/ci.yml/badge.svg)](https://github.com/zeigarn/paperline/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-2b3fd1)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/approval-dark.webp">
  <img src="docs/images/approval-light.webp" alt="An invoice on the left, the values that a model found on the right. The values are marked in yellow and wait for approval.">
</picture>

An invoice arrives. A model on your own hardware finds the supplier, the amounts and the bank account.
Fixed rules check the sums and whether each value really appears in the document. Then the workflow
waits, for minutes or for weeks, until a person has compared the values with the original. Only what
this person approved is stored and sent to accounting.

You build such workflows in a visual editor. The engine behind it keeps every step in PostgreSQL, so
nothing is lost if a worker, or every container at once, is killed in the middle.

## Try it

You need [Docker](https://docs.docker.com/get-started/get-docker/). No model, no key and no account is
necessary.

```bash
git clone https://github.com/zeigarn/paperline.git
cd paperline
cp .env.example .env
docker compose --profile demo up --build
```

Open <http://localhost:8088> and sign in. The password of all three accounts is
`paperline-demo-2026`.

| Account | Can |
| --- | --- |
| `operator@paperline.example` | upload documents, start and watch runs, edit drafts |
| `approver@paperline.example` | approve or reject |
| `admin@paperline.example` | publish workflows, manage people and destinations |

**A tour of three minutes**

1. As operator, start *Invoice approval* with `samples/invoices/invoice-aurora.pdf`.
2. As approver, compare the values with the PDF and approve them.
3. Look at <http://localhost:9099>: a small receiver shows the signed message with the approved
   values.
4. Start it again with `invoice-manipulated.pdf`. A sentence in this invoice tries to give the model
   another bank account. Would you have noticed?

The demo uses stored answers for the sample documents, and the interface says so. To read your own
documents, connect [a real model](docs/models.md).

## What it does

<img src="docs/images/editor.webp" alt="The workflow editor with the steps of the invoice approval and the settings of one step">

- **Visual editor** with branches, rules, undo and a check before publishing. Everything can also be
  done with a list and forms.
- **Fixed versions.** Publishing never changes a run that has already started.
- **PDF and text** as input, with field extraction and classification by a local model.
- **Approvals bound to exact values.** What was approved is what is sent, checked with a hash.
- **Signed webhooks** with a stable ID, retries and protection for the internal network.
- **Full history** of each run: every step, attempt, model answer and decision.

<img src="docs/images/run.webp" alt="The page of a run with its steps and the values that a model proposed">

- **Numbers from the real history**, with [a definition for each](docs/metrics.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/overview-dark.webp">
  <img src="docs/images/overview-light.webp" alt="The overview with the number of runs, failures and times of the last 30 days">
</picture>

- **Light, dark and phone.** Checked with axe for WCAG 2.2 AA in all three.

<img src="docs/images/phone.webp" alt="The overview, a run and an approval on a phone">

<sub>The pictures show demo data. All runs were really executed by the engine, with stored answers in
place of a model. A tool decided the approvals and moved finished runs to earlier days, so the times
say nothing about real use.</sub>

## How it works

```mermaid
flowchart LR
  browser["Browser"] --> web["nginx"] --> api["API<br/>FastAPI"]
  api --> db[("PostgreSQL<br/>state, queue, audit")]
  worker["Workers<br/>1 to n"] --> db
  worker --> model["Ollama"]
  worker -->|"approved values"| hook["Your systems"]
```

The parts that were interesting to build:

- **No message broker.** A result and the next steps are stored in one transaction. With a separate
  queue, a crash between the two could lose work. ([Why](docs/adr/0001-postgresql-as-the-queue.md))
- **Leases with a token.** A worker that was frozen cannot overwrite the result of its replacement.
  ([How](docs/execution.md#one-step-from-taking-to-storing))
- **An honest guarantee.** Results are accepted once. A webhook can arrive twice after a crash, always
  with the same ID. ([Details](docs/execution.md#what-is-guaranteed))
- **A graph that is unsafe cannot be published.** If the answer of a model could reach a webhook
  without a person, the editor says so and publishing is refused.
  ([Why](docs/adr/0004-a-person-before-every-webhook.md))
- **A measurement that justifies the caution.** Two of three tested models followed the
  manipulated invoice. ([Result](docs/security.md#real-models-were-deceived))

CI starts the built containers, kills all of them in the middle of the work and checks that every run
still ends correctly. [All tests and measurements](docs/testing.md)

**Built with** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL 18, React 19, TypeScript, React Flow,
Tailwind CSS, Playwright and Docker.

## Development approach

This project was developed with an AI-assisted software engineering workflow, and the AI had a large
part in it. An AI coding assistant wrote most of the code, the tests and the documentation. The project
owner set the goal, the scope and the requirements, approved the architecture and the main technical
decisions before the implementation began, and directed the design of the interface.

The code reviews before version 1.0 were made with AI tools too. They do not replace a review by an
independent person, which has not happened yet. For this reason, the project relies on evidence that
everybody can check: automated tests, [recorded decisions](docs/adr/README.md),
[repeatable measurements](docs/testing.md) and documented limits.

This is separate from the language model inside the product, whose answers always
[count as proposals](docs/security.md).

## Limits

Paperline is a portfolio project. Nobody independent has audited it. Do not use it for real personal data
without reading [what is missing](docs/security.md#what-is-missing-for-real-use). It also has:

- no text recognition for scans. A PDF without text is refused with a clear message
- no loops, no schedules and no incoming webhooks
- no correction of a value during an approval, only yes or no
- no separate areas for several teams or customers
- no warning if the same document is uploaded and approved a second time
- no reading of PDF files if the backend runs directly on macOS, without Docker. Every PDF is then
  reported as damaged, because macOS refuses the memory limit of the reader
- only small synthetic documents in its tests, all in English

## Documentation

| | |
| --- | --- |
| [Architecture](docs/architecture.md) | Parts, layers, the way of one invoice |
| [Execution](docs/execution.md) | States, branches, retries, guarantees |
| [Database](docs/database.md) | Diagram, tables, rules inside the database |
| [API](docs/api.md) | Conventions, routes, receiving webhooks |
| [Security](docs/security.md) | Threats, protection, what remains. [How to report a problem](SECURITY.md) |
| [Models](docs/models.md) | Ollama, stored answers, measured quality |
| [Tests](docs/testing.md) | Levels, results, throughput |
| [Running it](docs/operations.md) | Settings, HTTPS, backup, updates |
| [Decisions](docs/adr/README.md) | Nine decisions with their price |

[Contributing](CONTRIBUTING.md) explains the setup for development. [Changelog](CHANGELOG.md).
[MIT licence](LICENSE).
