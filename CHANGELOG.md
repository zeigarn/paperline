# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com), the versions follow
[Semantic Versioning](https://semver.org).

## [Unreleased]

## [1.1.0] - 2027-01-01

The interface in Turkish. Nothing changes in the workflows, the API or the database.

### Added

- The interface in Turkish. The browser decides the language, and everybody can change it on the page
  for signing in and in the settings. Names that people gave and values of documents stay as they are
- A demo with Turkish names: `node tools/demo-tr.ts` in `frontend/`

## [1.0.1] - 2026-12-31

Corrects the findings of a code review of 1.0.0, which was made with an AI tool. It also contains the new
look of the interface. Please read [what to do when updating](docs/operations.md#from-100-to-101).

### Security

- A webhook with a fixed text could run without an approval because of what a document contains. Now every
  way from a document or a model to a webhook needs an approval
- A branch after the approval could choose a webhook by looking at an answer of the model that nobody had
  approved, or at a value that was rejected. Both are refused
- A version that was published with one of these ways cannot be started any more, and a waiting run of it
  does not send
- A worker that had lost its step, or whose run was cancelled, could still send a webhook, or a document to
  the model. It now asks the database after connecting and before the first byte. A very short gap remains
  and is documented
- On Linux, the process that reads PDF files could read the environment of the worker with its keys
- `/api/docs` does not load anything from a public CDN any more

### Added

- Before the same case is approved a second time, the approver sees the earlier approval, has to confirm it
  and to give a reason. Found by the same file, or by values that the workflow names
- The start form says that a file was used before, and "Run again" asks if the run had an effect
- `rerun_of` in the message of a repeated run
- What happens after a rejection, apart from what happens after an approval
- A note at results of rules that follow from values of a model
- `paperline check-storage` finds stored files without a document and can delete them
- Currencies in contracts, and Swiss francs and Turkish liras in invoices
- Italian and Turkish sample documents, and eight different attacks in the measurement of the models
- A run of the complete application with a real model, on demand

### Changed

- AI steps have 600 seconds and two attempts by default, before it was 120 seconds and three. The highest
  limit is 1800 seconds
- The default model is `qwen3:4b`. `qwen3:8b` was too slow for the old limit without a graphics card
- Every answer with a status of 500 to 599 is tried again, as the documentation said
- The document lies as paper on a dark green desk, and yellow marks only what a model proposed
- While a request is open, lines lead from the words in the document to the values, also for Italian and
  Turkish dates
- A run that ended with a “no” says “Rejected”, and a failed check says “Did not pass”. Before, both
  said “Succeeded”
- On a narrow screen the decision comes after the document
- The sign-in page does not say any more that nothing leaves the office unsigned. That was too much
- The colours need Chrome or Edge 123, Firefox 120 or Safari 17.5, or a newer version

### Fixed

- PDF files can be read on macOS without Docker, and on systems with a lower memory limit for the service.
  Before, every file was called damaged
- A damaged file, too much memory, too much time, a crash of the reader and a server without limits have
  different messages
- A failed check is marked on the approval page whatever the name of its value is
- If a page of the interface cannot be loaded, for example after an update, the rest stays usable
- A double click on “Create workflow” makes one workflow
- A dialog starts in its first field and gives the focus back when it closes
- On a phone, a step opens where it can be seen, and the list of runs says why a run failed
- The tests of the editor failed on a busy computer, because they measured how fast it loads files

## [1.0.0] - 2026-12-31

The first release.

### Added

- Workflow engine on PostgreSQL: leases, retries, recovery of lost work, branches that meet again
- Workflows with drafts, validation and fixed versions
- Steps: manual start, document upload, read document, extract fields, classify, check rules, branch,
  approval, save record, send webhook
- Reading PDF and text files in a separate, limited process
- Local models with Ollama, and stored answers for the sample documents
- Approvals that are bound to the exact values
- Signed webhooks to registered destinations, with protection for the internal network
- Accounts with three roles, sessions, slowed-down password attempts and an activity log
- Web interface with a visual editor, an overview, a run history, and a light, a dark and a phone view
- Docker Compose installation with demo data, backup and restore scripts
- Tools that measure throughput and models

[Unreleased]: https://github.com/zeigarn/paperline/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/zeigarn/paperline/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/zeigarn/paperline/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/zeigarn/paperline/releases/tag/v1.0.0
