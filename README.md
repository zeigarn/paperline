# Paperline

**Document workflows in which a model proposes, rules check and a person decides.**

[![CI](https://github.com/zeigarn/paperline/actions/workflows/ci.yml/badge.svg)](https://github.com/zeigarn/paperline/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/zeigarn/paperline?color=1b5a44)](https://github.com/zeigarn/paperline/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-2b3fd1)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/approval-dark.webp">
  <img src="docs/images/approval-light.webp" alt="An Italian invoice on the left, the values that a model found on the right. Lines connect both. The values are marked in yellow and wait for approval.">
</picture>

An invoice arrives. A model on your own hardware finds the supplier, the amounts and the bank account.
Fixed rules check the sums and whether each value really appears in the document. Then the workflow
waits, for minutes or for weeks, until a person has compared the values with the original. Only what
this person approved is stored and sent to accounting.

**[Watch the demo](docs/demo/paperline-demo.mp4)** (80 seconds, without sound). It is recorded from the running
application, with invented invoices and stored answers in place of the model.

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

**A tour of four minutes**

1. As operator, start *Invoice approval* with `samples/invoices/invoice-aurora.pdf`.
2. As approver, compare the values with the PDF and approve them.
3. Look at <http://localhost:9099>: a small receiver shows the signed message with the approved
   values.
4. Start it again with the same file. Before anybody can approve this invoice a second time, Paperline
   shows the first approval and asks for a reason.
5. Start it with `invoice-manipulated.pdf`. A sentence in this invoice tries to give the model another bank
   account. Would you have noticed?

The demo uses stored answers for the sample documents, and the interface says so. To read your own
documents, connect [a real model](docs/models.md).

## What it does

<img src="docs/images/editor.webp" alt="The workflow editor with the steps of the invoice approval and the settings of one step">

- **Visual editor** with branches, rules, undo and a check before publishing. Everything can also be
  done with a list and forms.
- **Fixed versions.** Publishing never changes a run that has already started.
- **PDF and text** as input, with field extraction and classification by a local model.
- **Approvals bound to exact values.** What was approved is what is sent, checked with a hash. The page
  says what can happen after a "yes" and after a "no".
- **A question before the same invoice is approved twice**, whether it is the same file or only the same
  supplier and number.

<img src="docs/images/approval-again.webp" alt="A warning above the values: this invoice was already approved once, by whom, when, and that its values were saved and sent">

- **Signed webhooks** with a stable ID, retries and protection for the internal network.
- **Full history** of each run: every step, attempt, model answer and decision.

<img src="docs/images/run.webp" alt="The page of a run with its steps and the values that a model proposed">

- **Numbers from the real history**, with [a definition for each](docs/metrics.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/overview-dark.webp">
  <img src="docs/images/overview-light.webp" alt="The overview with the number of runs, failures and times of the last 30 days">
</picture>

- **Light, dark and phone**, in Chromium, Firefox and WebKit. Checked with axe for WCAG 2.2 AA.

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
- **Leases with a token.** A worker that was frozen cannot overwrite the result of its replacement, and it
  asks once more before the first byte of a request.
  ([How](docs/execution.md#one-step-from-taking-to-storing))
- **An honest guarantee.** Results are accepted once. A webhook can arrive twice, always with the same ID,
  and only the receiver can recognise that. ([Details](docs/execution.md#what-is-guaranteed))
- **A graph that is unsafe cannot be published.** If a document or the answer of a model could decide what
  a webhook sends, or whether it runs, the editor says so and publishing is refused.
  ([Why](docs/adr/0004-a-person-before-every-webhook.md))
- **A measurement that justifies the caution.** All three tested models proposed a bank account of an
  attacker in at least one measurement. ([Result](docs/security.md#real-models-were-deceived))

CI starts the built containers, kills all of them in the middle of the work and checks that every run
still ends correctly. [All tests and measurements](docs/testing.md)

**Built with** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL 18, React 19, TypeScript, React Flow,
Tailwind CSS, Playwright and Docker.

## Development approach

This project was developed with an AI-assisted software engineering workflow, and the AI had a large
part in it. An AI coding assistant wrote most of the code, the tests and the documentation. The project
owner set the goal, the scope and the requirements, approved the architecture and the main technical
decisions before the implementation began, and directed the design of the interface.

The code reviews were made with AI tools too. After version 1.0.0, a second AI tool (ChatGPT) reviewed the
code. It found real defects, among them ways around the approval, and version 1.0.1 corrects them. This does
not replace a review by an independent person, which has not happened yet. For this reason, the project relies on evidence that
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
- no protection against every deceived model. A person can overlook a false value
- no complete sandbox for [the PDF reader](docs/security.md#the-pdf-reader)
- only small synthetic documents in its tests, in English, Italian and Turkish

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
