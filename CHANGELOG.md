# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com), the versions follow
[Semantic Versioning](https://semver.org).

## [Unreleased]

Only documentation. The code is the same as in 1.0.0.

### Added

- How the project was developed with AI tools
- A security policy
- Which parts of the tests are real and which are simulated
- When an approval is necessary and when it is not
- What a receiver cannot recognise: a run that is started again sends a new message
- The complete results of the model measurement
- The default time limit of AI steps can be too short for larger models without a graphics card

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

[Unreleased]: https://github.com/zeigarn/paperline/compare/v1.0.0...main
[1.0.0]: https://github.com/zeigarn/paperline/releases/tag/v1.0.0
