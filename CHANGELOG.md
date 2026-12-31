# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com), the versions follow
[Semantic Versioning](https://semver.org).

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

[1.0.0]: https://github.com/zeigarn/paperline/releases/tag/v1.0.0
